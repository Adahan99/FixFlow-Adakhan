"""Technician profiles, skills, weekly availability and time off (SCHED-01, ORG-01, ROLE-05)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import and_, delete, func, select

from app.api.deps import DB, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import (
    OrganizationMembership,
    Skill,
    TechnicianAvailability,
    TechnicianProfile,
    TechnicianSkill,
    TechnicianTimeOff,
    User,
)
from app.models.enums import Role
from app.schemas.common import Page, Pagination
from app.schemas.organization import SkillBrief
from app.schemas.scheduling import (
    AvailabilitySet,
    SkillsSet,
    TechnicianCreate,
    TechnicianOut,
    TechnicianUpdate,
    TimeOffCreate,
    TimeOffOut,
)
from app.services.audit import record_audit

router = APIRouter(prefix="/technicians", tags=["Technicians"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]
AdminOnly = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN))]
TechnicianOnly = Annotated[OrgContext, Depends(require_roles(Role.TECHNICIAN))]


async def _profile(
    db, ctx: OrgContext, tech_id: uuid.UUID, lock: bool = False
) -> TechnicianProfile:
    stmt = select(TechnicianProfile).where(
        TechnicianProfile.id == tech_id, TechnicianProfile.organization_id == ctx.organization_id
    )
    if lock:
        stmt = stmt.with_for_update()
    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Technician")
    return profile


async def _outs(
    db, ctx: OrgContext, rows: list[tuple[TechnicianProfile, User]]
) -> list[TechnicianOut]:
    ids = [p.id for p, _ in rows]
    skills: dict[uuid.UUID, list[SkillBrief]] = {i: [] for i in ids}
    if ids:
        for tech_id, skill in (
            await db.execute(
                select(TechnicianSkill.technician_profile_id, Skill)
                .join(
                    Skill,
                    and_(
                        Skill.id == TechnicianSkill.skill_id,
                        Skill.organization_id == TechnicianSkill.organization_id,
                    ),
                )
                .where(
                    TechnicianSkill.organization_id == ctx.organization_id,
                    TechnicianSkill.technician_profile_id.in_(ids),
                )
                .order_by(Skill.name)
            )
        ).all():
            skills[tech_id].append(SkillBrief.model_validate(skill))
    return [
        TechnicianOut(
            id=p.id,
            user_id=p.user_id,
            full_name=u.full_name,
            email=u.email,
            phone=p.phone,
            is_active=p.is_active,
            skills=skills[p.id],
        )
        for p, u in rows
    ]


async def _one(db, ctx: OrgContext, profile: TechnicianProfile) -> TechnicianOut:
    user = (await db.execute(select(User).where(User.id == profile.user_id))).scalar_one()
    return (await _outs(db, ctx, [(profile, user)]))[0]


async def _check_skills(db, ctx: OrgContext, skill_ids: list[uuid.UUID]) -> None:
    if not skill_ids:
        return
    found = set(
        (
            await db.execute(
                select(Skill.id).where(
                    Skill.organization_id == ctx.organization_id,
                    Skill.is_active,
                    Skill.id.in_(skill_ids),
                )
            )
        ).scalars()
    )
    if found != set(skill_ids):
        raise BusinessRuleError("Some skill_ids do not exist or are inactive", "INVALID_SKILL")


@router.get("", response_model=Page[TechnicianOut])
async def list_technicians(
    ctx: Staff,
    db: DB,
    pg: Pagination,
    is_active: bool | None = None,
    skill_id: uuid.UUID | None = None,
):
    base = (
        select(TechnicianProfile, User)
        .join(User, User.id == TechnicianProfile.user_id)
        .where(TechnicianProfile.organization_id == ctx.organization_id)
    )
    if is_active is not None:
        base = base.where(TechnicianProfile.is_active == is_active)
    if skill_id:
        base = base.where(
            TechnicianProfile.id.in_(
                select(TechnicianSkill.technician_profile_id).where(
                    TechnicianSkill.organization_id == ctx.organization_id,
                    TechnicianSkill.skill_id == skill_id,
                )
            )
        )
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(User.full_name, TechnicianProfile.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).all()
    return Page(
        items=await _outs(db, ctx, [(p, u) for p, u in rows]),
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("", response_model=TechnicianOut, status_code=201)
async def create_technician(data: TechnicianCreate, ctx: AdminOnly, db: DB):
    """Creates the profile of an active TECHNICIAN member of this organization (ORG-01)."""
    member = (
        await db.execute(
            select(OrganizationMembership.id).where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.user_id == data.user_id,
                OrganizationMembership.role == Role.TECHNICIAN,
                OrganizationMembership.is_active,
            )
        )
    ).first()
    if member is None:
        raise BusinessRuleError(
            "The user is not an active technician of this organization", "NOT_A_TECHNICIAN"
        )
    exists = (
        await db.execute(
            select(TechnicianProfile.id).where(
                TechnicianProfile.organization_id == ctx.organization_id,
                TechnicianProfile.user_id == data.user_id,
            )
        )
    ).first()
    if exists:
        raise ConflictError("The technician profile already exists", "DUPLICATE_RESOURCE")
    await _check_skills(db, ctx, data.skill_ids)
    profile = TechnicianProfile(
        id=uuid.uuid4(), organization_id=ctx.organization_id, user_id=data.user_id, phone=data.phone
    )
    db.add(profile)
    await db.flush()
    for skill_id in dict.fromkeys(data.skill_ids):
        db.add(
            TechnicianSkill(
                organization_id=ctx.organization_id,
                technician_profile_id=profile.id,
                skill_id=skill_id,
            )
        )
    record_audit(
        db,
        action="TECHNICIAN_CREATED",
        entity_type="TechnicianProfile",
        entity_id=profile.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"user_id": data.user_id, "skill_ids": data.skill_ids},
        ip_address=ctx.ip,
    )
    await db.commit()
    return await _one(db, ctx, profile)


async def _own_profile(db, ctx: OrgContext) -> TechnicianProfile:
    profile = (
        await db.execute(
            select(TechnicianProfile).where(
                TechnicianProfile.organization_id == ctx.organization_id,
                TechnicianProfile.user_id == ctx.user_id,
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Technician profile")
    return profile


# Technician self-service reads for the Android app (MOB-02). Declared before the
# ``/{technician_id}`` routes so that "me" is never parsed as an id.
@router.get("/me", response_model=TechnicianOut)
async def get_own_profile(ctx: TechnicianOnly, db: DB):
    return await _one(db, ctx, await _own_profile(db, ctx))


@router.get("/me/availability", response_model=AvailabilitySet)
async def get_own_availability(ctx: TechnicianOnly, db: DB):
    return await _availability_of(db, ctx, await _own_profile(db, ctx))


@router.get("/me/time-off", response_model=Page[TimeOffOut])
async def list_own_time_off(ctx: TechnicianOnly, db: DB, pg: Pagination):
    return await _time_off_page(db, ctx, await _own_profile(db, ctx), pg)


@router.get("/{technician_id}", response_model=TechnicianOut)
async def get_technician(technician_id: uuid.UUID, ctx: Staff, db: DB):
    return await _one(db, ctx, await _profile(db, ctx, technician_id))


@router.patch("/{technician_id}", response_model=TechnicianOut)
async def update_technician(
    technician_id: uuid.UUID, data: TechnicianUpdate, ctx: AdminOnly, db: DB
):
    """Deactivation keeps history and existing visits but forbids new assignments (ROLE-05)."""
    profile = await _profile(db, ctx, technician_id, lock=True)
    changes = data.model_dump(exclude_unset=True)
    before = {k: getattr(profile, k) for k in changes}
    for key, value in changes.items():
        if key == "is_active" and value is None:
            continue
        setattr(profile, key, value)
    record_audit(
        db,
        action="TECHNICIAN_DEACTIVATED"
        if changes.get("is_active") is False
        else "TECHNICIAN_UPDATED",
        entity_type="TechnicianProfile",
        entity_id=profile.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after=changes,
        ip_address=ctx.ip,
    )
    await db.commit()
    return await _one(db, ctx, profile)


@router.put("/{technician_id}/skills", response_model=TechnicianOut)
async def set_skills(technician_id: uuid.UUID, data: SkillsSet, ctx: AdminOnly, db: DB):
    profile = await _profile(db, ctx, technician_id, lock=True)
    await _check_skills(db, ctx, data.skill_ids)
    before = sorted(
        str(s)
        for s in (
            await db.execute(
                select(TechnicianSkill.skill_id).where(
                    TechnicianSkill.organization_id == ctx.organization_id,
                    TechnicianSkill.technician_profile_id == profile.id,
                )
            )
        ).scalars()
    )
    await db.execute(
        delete(TechnicianSkill).where(
            TechnicianSkill.organization_id == ctx.organization_id,
            TechnicianSkill.technician_profile_id == profile.id,
        )
    )
    for skill_id in dict.fromkeys(data.skill_ids):
        db.add(
            TechnicianSkill(
                organization_id=ctx.organization_id,
                technician_profile_id=profile.id,
                skill_id=skill_id,
            )
        )
    record_audit(
        db,
        action="TECHNICIAN_SKILLS_UPDATED",
        entity_type="TechnicianProfile",
        entity_id=profile.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"skill_ids": before},
        after={"skill_ids": sorted(str(s) for s in set(data.skill_ids))},
        ip_address=ctx.ip,
    )
    await db.commit()
    return await _one(db, ctx, profile)


async def _availability_of(db, ctx: OrgContext, profile: TechnicianProfile) -> AvailabilitySet:
    rows = (
        await db.execute(
            select(TechnicianAvailability)
            .where(
                TechnicianAvailability.organization_id == ctx.organization_id,
                TechnicianAvailability.technician_profile_id == profile.id,
            )
            .order_by(TechnicianAvailability.weekday, TechnicianAvailability.start_time)
        )
    ).scalars()
    return AvailabilitySet(
        intervals=[
            {"weekday": r.weekday, "start_time": r.start_time, "end_time": r.end_time}
            for r in rows  # type: ignore[list-item]
        ]
    )


@router.get("/{technician_id}/availability", response_model=AvailabilitySet)
async def get_availability(technician_id: uuid.UUID, ctx: Staff, db: DB):
    return await _availability_of(db, ctx, await _profile(db, ctx, technician_id))


@router.put("/{technician_id}/availability", response_model=AvailabilitySet)
async def set_availability(technician_id: uuid.UUID, data: AvailabilitySet, ctx: Staff, db: DB):
    """Replaces the weekly availability (organization-local times). Existing visits are kept."""
    profile = await _profile(db, ctx, technician_id, lock=True)
    before = await get_availability(technician_id, ctx, db)
    await db.execute(
        delete(TechnicianAvailability).where(
            TechnicianAvailability.organization_id == ctx.organization_id,
            TechnicianAvailability.technician_profile_id == profile.id,
        )
    )
    for iv in data.intervals:
        db.add(
            TechnicianAvailability(
                organization_id=ctx.organization_id,
                technician_profile_id=profile.id,
                weekday=iv.weekday,
                start_time=iv.start_time,
                end_time=iv.end_time,
            )
        )
    record_audit(
        db,
        action="TECHNICIAN_AVAILABILITY_UPDATED",
        entity_type="TechnicianProfile",
        entity_id=profile.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before.model_dump(mode="json"),
        after=data.model_dump(mode="json"),
        ip_address=ctx.ip,
    )
    await db.commit()
    return data


async def _time_off_page(
    db, ctx: OrgContext, profile: TechnicianProfile, pg: Pagination
) -> Page[TimeOffOut]:
    base = select(TechnicianTimeOff).where(
        TechnicianTimeOff.organization_id == ctx.organization_id,
        TechnicianTimeOff.technician_profile_id == profile.id,
    )
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(TechnicianTimeOff.start_at).offset(pg.offset).limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[TimeOffOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.get("/{technician_id}/time-off", response_model=Page[TimeOffOut])
async def list_time_off(technician_id: uuid.UUID, ctx: Staff, db: DB, pg: Pagination):
    return await _time_off_page(db, ctx, await _profile(db, ctx, technician_id), pg)


@router.post("/{technician_id}/time-off", response_model=TimeOffOut, status_code=201)
async def add_time_off(technician_id: uuid.UUID, data: TimeOffCreate, ctx: Staff, db: DB):
    profile = await _profile(db, ctx, technician_id)
    row = TechnicianTimeOff(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        technician_profile_id=profile.id,
        start_at=data.start_at,
        end_at=data.end_at,
        reason=data.reason,
    )
    db.add(row)
    record_audit(
        db,
        action="TECHNICIAN_TIME_OFF_ADDED",
        entity_type="TechnicianProfile",
        entity_id=profile.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after=data.model_dump(mode="json"),
        ip_address=ctx.ip,
    )
    await db.commit()
    return row


@router.delete("/{technician_id}/time-off/{time_off_id}", status_code=204)
async def remove_time_off(technician_id: uuid.UUID, time_off_id: uuid.UUID, ctx: Staff, db: DB):
    profile = await _profile(db, ctx, technician_id)
    row = (
        await db.execute(
            select(TechnicianTimeOff).where(
                TechnicianTimeOff.id == time_off_id,
                TechnicianTimeOff.organization_id == ctx.organization_id,
                TechnicianTimeOff.technician_profile_id == profile.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Time off")
    await db.delete(row)
    record_audit(
        db,
        action="TECHNICIAN_TIME_OFF_REMOVED",
        entity_type="TechnicianProfile",
        entity_id=profile.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"start_at": row.start_at, "end_at": row.end_at},
        ip_address=ctx.ip,
    )
    await db.commit()
    return Response(status_code=204)

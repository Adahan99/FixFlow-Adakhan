"""Technician scheduling rules shared by assignment, candidates and the timeline (SCHED-01..07).

Availability is stored as weekly local-time intervals in the organization's timezone; every
instant that leaves this module is UTC. Overlap between two active visits of one technician is
NOT decided here: PostgreSQL's EXCLUDE constraint is the only authority (SCHED-03/04). The
``has_conflict`` flag computed for candidates is informational.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError
from app.models import (
    Assignment,
    CategoryRequiredSkill,
    OrganizationMembership,
    ServiceCategory,
    Skill,
    TechnicianAvailability,
    TechnicianProfile,
    TechnicianSkill,
    TechnicianTimeOff,
    User,
)
from app.models.enums import ACTIVE_ASSIGNMENT_STATUSES, Role

MIN_VISIT = timedelta(minutes=30)


def validate_window(start: datetime, end: datetime, now: datetime | None = None) -> None:
    """Visit window rules of SCHED-02 that do not depend on the technician."""
    now = now or datetime.now(UTC)
    if end <= start:
        raise BusinessRuleError("end_at must be strictly after start_at", "INVALID_TIME_WINDOW")
    if end - start < MIN_VISIT:
        raise BusinessRuleError("A visit must last at least 30 minutes", "VISIT_TOO_SHORT")
    if start < now:
        raise BusinessRuleError("A visit cannot start in the past", "VISIT_IN_THE_PAST")


def availability_windows(
    weekly: list[tuple[int, time, time]], tz: ZoneInfo, local_date: date
) -> list[tuple[datetime, datetime]]:
    """UTC windows of one local calendar day."""
    windows = []
    for weekday, start, end in sorted(weekly):
        if weekday == local_date.weekday():
            windows.append(
                (
                    datetime.combine(local_date, start, tzinfo=tz).astimezone(UTC),
                    datetime.combine(local_date, end, tzinfo=tz).astimezone(UTC),
                )
            )
    return windows


def within_availability(
    weekly: list[tuple[int, time, time]], tz: ZoneInfo, start: datetime, end: datetime
) -> bool:
    """The whole visit must lie inside ONE availability interval of ONE local day."""
    local_start, local_end = start.astimezone(tz), end.astimezone(tz)
    if local_start.date() != local_end.date():
        return False
    return any(
        w_start <= start and end <= w_end
        for w_start, w_end in availability_windows(weekly, tz, local_start.date())
    )


@dataclass
class Evaluation:
    technician_profile_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    is_active: bool
    has_skills: bool = True
    missing_skills: list[str] = field(default_factory=list)
    is_available: bool = True
    on_time_off: bool = False
    has_conflict: bool = False
    load_minutes: int = 0
    reasons: list[str] = field(default_factory=list)

    @property
    def eligible(self) -> bool:
        return (
            self.is_active
            and self.has_skills
            and self.is_available
            and not self.on_time_off
            and not self.has_conflict
        )


async def required_skill_names(db: AsyncSession, org: uuid.UUID, category_id: uuid.UUID) -> dict:
    rows = await db.execute(
        select(Skill.id, Skill.name)
        .join(
            CategoryRequiredSkill,
            and_(
                CategoryRequiredSkill.skill_id == Skill.id,
                CategoryRequiredSkill.organization_id == Skill.organization_id,
            ),
        )
        .where(
            CategoryRequiredSkill.organization_id == org,
            CategoryRequiredSkill.category_id == category_id,
        )
    )
    return {row[0]: row[1] for row in rows.all()}


async def category_of(db: AsyncSession, org: uuid.UUID, category_id: uuid.UUID) -> ServiceCategory:
    return (
        await db.execute(
            select(ServiceCategory).where(
                ServiceCategory.id == category_id, ServiceCategory.organization_id == org
            )
        )
    ).scalar_one()


async def evaluate_technicians(
    db: AsyncSession,
    *,
    org: uuid.UUID,
    tz_name: str,
    category_id: uuid.UUID,
    start: datetime,
    end: datetime,
    technician_ids: list[uuid.UUID] | None = None,
    include_inactive: bool = False,
    ignore_request_id: uuid.UUID | None = None,
) -> list[Evaluation]:
    """Per-technician suitability for [start, end). Members of this organization only."""
    tz = ZoneInfo(tz_name)
    stmt = (
        select(TechnicianProfile, User)
        .join(User, User.id == TechnicianProfile.user_id)
        .join(
            OrganizationMembership,
            and_(
                OrganizationMembership.organization_id == TechnicianProfile.organization_id,
                OrganizationMembership.user_id == TechnicianProfile.user_id,
            ),
        )
        .where(
            TechnicianProfile.organization_id == org,
            OrganizationMembership.role == Role.TECHNICIAN,
            OrganizationMembership.is_active,
            User.is_active,
        )
        .order_by(User.full_name, TechnicianProfile.id)
    )
    if not include_inactive:
        stmt = stmt.where(TechnicianProfile.is_active)
    if technician_ids is not None:
        stmt = stmt.where(TechnicianProfile.id.in_(technician_ids))
    profiles = (await db.execute(stmt)).all()
    if not profiles:
        return []
    ids = [p.id for p, _ in profiles]

    required = await required_skill_names(db, org, category_id)
    have: dict[uuid.UUID, set[uuid.UUID]] = {i: set() for i in ids}
    for tech_id, skill_id in await db.execute(
        select(TechnicianSkill.technician_profile_id, TechnicianSkill.skill_id)
        .join(
            Skill,
            and_(
                Skill.id == TechnicianSkill.skill_id,
                Skill.organization_id == TechnicianSkill.organization_id,
            ),
        )
        .where(
            TechnicianSkill.organization_id == org,
            TechnicianSkill.technician_profile_id.in_(ids),
            Skill.is_active,
        )
    ):
        have[tech_id].add(skill_id)

    weekly: dict[uuid.UUID, list[tuple[int, time, time]]] = {i: [] for i in ids}
    for row in (
        await db.execute(
            select(TechnicianAvailability).where(
                TechnicianAvailability.organization_id == org,
                TechnicianAvailability.technician_profile_id.in_(ids),
            )
        )
    ).scalars():
        weekly[row.technician_profile_id].append((row.weekday, row.start_time, row.end_time))

    time_off = set(
        (
            await db.execute(
                select(TechnicianTimeOff.technician_profile_id).where(
                    TechnicianTimeOff.organization_id == org,
                    TechnicianTimeOff.technician_profile_id.in_(ids),
                    TechnicianTimeOff.start_at < end,
                    TechnicianTimeOff.end_at > start,
                )
            )
        ).scalars()
    )

    def active_visits(extra):
        stmt = select(
            Assignment.technician_profile_id,
            func.coalesce(
                func.sum(
                    func.extract(
                        "epoch",
                        func.least(Assignment.end_at, extra[1])
                        - func.greatest(Assignment.start_at, extra[0]),
                    )
                    / 60
                ),
                0,
            ),
        ).where(
            Assignment.organization_id == org,
            Assignment.technician_profile_id.in_(ids),
            Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            Assignment.start_at < extra[1],
            Assignment.end_at > extra[0],
        )
        if ignore_request_id:
            stmt = stmt.where(Assignment.service_request_id != ignore_request_id)
        return stmt.group_by(Assignment.technician_profile_id)

    conflicts = {t for t, _ in (await db.execute(active_visits((start, end)))).all()}
    local_day = start.astimezone(tz).date()
    day_start = datetime.combine(local_day, time(0), tzinfo=tz).astimezone(UTC)
    day_end = datetime.combine(local_day + timedelta(days=1), time(0), tzinfo=tz).astimezone(UTC)
    load = {t: int(m) for t, m in (await db.execute(active_visits((day_start, day_end)))).all()}

    result = []
    for profile, user in profiles:
        ev = Evaluation(profile.id, user.id, user.full_name, user.email, profile.is_active)
        missing = sorted(name for sid, name in required.items() if sid not in have[profile.id])
        ev.missing_skills, ev.has_skills = missing, not missing
        ev.is_available = within_availability(weekly[profile.id], tz, start, end)
        ev.on_time_off = profile.id in time_off
        ev.has_conflict = profile.id in conflicts
        ev.load_minutes = load.get(profile.id, 0)
        if not ev.is_active:
            ev.reasons.append("Technician is deactivated")
        if missing:
            ev.reasons.append("Missing required skills: " + ", ".join(missing))
        if not ev.is_available:
            ev.reasons.append("The visit is outside the technician's weekly availability")
        if ev.on_time_off:
            ev.reasons.append("The technician is on time off during the visit")
        if ev.has_conflict:
            ev.reasons.append("The technician already has a visit in this time window")
        result.append(ev)
    return result

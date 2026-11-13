"""Test data helpers that write straight to the test database."""

import io
import itertools
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import (
    Asset,
    Assignment,
    AuditEvent,
    EvidenceFile,
    Organization,
    OrganizationMembership,
    Property,
    PropertyCustomer,
    Role,
    ServiceCategory,
    ServiceRequest,
    TechnicianProfile,
    User,
)

PASSWORD = "Correct-Horse-9!"
_HASH = hash_password(PASSWORD)


async def make_org(name: str = "Org", tz: str = "Asia/Bishkek") -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        org = Organization(id=uuid.uuid4(), name=name, timezone=tz)
        db.add(org)
        await db.commit()
        return org.id


async def make_user(
    email: str, *, active: bool = True, password_hash: str | None = None
) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        user = User(
            id=uuid.uuid4(),
            email=email.lower(),
            full_name=email.split("@")[0].title() + " Test",
            password_hash=password_hash or _HASH,
            is_active=active,
        )
        db.add(user)
        await db.commit()
        return user.id


async def make_member(org_id: uuid.UUID, user_id: uuid.UUID, role: Role) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        m = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org_id, user_id=user_id, role=role
        )
        db.add(m)
        await db.commit()
        return m.id


async def make_staff(org_id: uuid.UUID, email: str, role: Role) -> uuid.UUID:
    user_id = await make_user(email)
    await make_member(org_id, user_id, role)
    return user_id


@dataclass
class Session:
    email: str
    access: str
    refresh: str
    user_id: str
    raw: dict = field(default_factory=dict)

    def h(self, org_id: uuid.UUID | str | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.access}"}
        if org_id is not None:
            headers["X-Organization-Id"] = str(org_id)
        return headers


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Session:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    body = r.json()
    return Session(email, body["access_token"], body["refresh_token"], body["user"]["id"], body)


async def make_property(
    org_id: uuid.UUID, name: str = "Plaza", customers: tuple[uuid.UUID, ...] = ()
) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        prop = Property(id=uuid.uuid4(), organization_id=org_id, name=name, address="1 Main Street")
        db.add(prop)
        await db.flush()
        for c in customers:
            db.add(PropertyCustomer(organization_id=org_id, property_id=prop.id, user_id=c))
        await db.commit()
        return prop.id


async def make_technician(org_id: uuid.UUID, email: str) -> tuple[uuid.UUID, uuid.UUID]:
    """Returns (user_id, technician_profile_id)."""
    user_id = await make_staff(org_id, email, Role.TECHNICIAN)
    async with AsyncSessionLocal() as db:
        profile = TechnicianProfile(id=uuid.uuid4(), organization_id=org_id, user_id=user_id)
        db.add(profile)
        await db.commit()
        return user_id, profile.id


async def make_request(org_id: uuid.UUID, customer_id: uuid.UUID) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        cat = ServiceCategory(id=uuid.uuid4(), organization_id=org_id, name=f"Cat {uuid.uuid4()}")
        prop = Property(id=uuid.uuid4(), organization_id=org_id, name="P", address="Somewhere 1")
        db.add_all([cat, prop])
        await db.flush()
        req = ServiceRequest(
            id=uuid.uuid4(),
            organization_id=org_id,
            customer_id=customer_id,
            category_id=cat.id,
            property_id=prop.id,
            title="Leaking pipe",
            description="Water is leaking from the ceiling in the lobby.",
            sla_budget_minutes=480,
        )
        db.add(req)
        await db.commit()
        return req.id


async def audit_actions(org_id: uuid.UUID | None = None) -> list[str]:
    async with AsyncSessionLocal() as db:
        stmt = select(AuditEvent.action).order_by(AuditEvent.created_at)
        if org_id is not None:
            stmt = stmt.where(AuditEvent.organization_id == org_id)
        return list((await db.execute(stmt)).scalars())


def hours_from_now(h: float) -> datetime:
    return datetime.now(UTC) + timedelta(hours=h)


# ---------------------------------------------------------------------------------------------
from PIL import Image  # noqa: E402

from app.models.enums import (  # noqa: E402
    AssetStatus,
    AssignmentStatus,
    FileKind,
    Priority,
    RequestStatus,
)

_slot = itertools.count(1)


def png_bytes(width: int = 12, height: int = 8, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(buf, format=fmt)
    return buf.getvalue()


async def make_category(
    org_id: uuid.UUID, name: str | None = None, active: bool = True
) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        cat = ServiceCategory(
            id=uuid.uuid4(),
            organization_id=org_id,
            name=name or f"Category {uuid.uuid4().hex[:8]}",
            is_active=active,
        )
        db.add(cat)
        await db.commit()
        return cat.id


async def make_asset(
    org_id: uuid.UUID,
    property_id: uuid.UUID,
    code: str | None = None,
    status: AssetStatus = AssetStatus.ACTIVE,
) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        asset = Asset(
            id=uuid.uuid4(),
            organization_id=org_id,
            property_id=property_id,
            code=code or f"A-{uuid.uuid4().hex[:8]}",
            name="Chiller",
            asset_type="HVAC",
            status=status,
        )
        db.add(asset)
        await db.commit()
        return asset.id


_ASSIGNED = {
    RequestStatus.SCHEDULED: AssignmentStatus.SCHEDULED,
    RequestStatus.ACCEPTED: AssignmentStatus.ACCEPTED,
    RequestStatus.IN_PROGRESS: AssignmentStatus.IN_PROGRESS,
    RequestStatus.BLOCKED: AssignmentStatus.BLOCKED,
    RequestStatus.COMPLETED: AssignmentStatus.COMPLETED,
    RequestStatus.REOPENED: AssignmentStatus.COMPLETED,
    RequestStatus.CLOSED: AssignmentStatus.COMPLETED,
}


async def make_request_in_state(
    org_id: uuid.UUID,
    customer_id: uuid.UUID,
    status: RequestStatus,
    *,
    technician_profile_id: uuid.UUID | None = None,
    property_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    priority: Priority = Priority.NORMAL,
    title: str = "Leaking pipe in lobby",
    photo: bool = True,
    created_at: datetime | None = None,
) -> uuid.UUID:
    """A consistent request (+ assignment/photo) directly in the given state."""
    category_id = category_id or await make_category(org_id)
    property_id = property_id or await make_property(org_id, customers=(customer_id,))
    async with AsyncSessionLocal() as db:
        now = datetime.now(UTC)
        req = ServiceRequest(
            id=uuid.uuid4(),
            organization_id=org_id,
            customer_id=customer_id,
            category_id=category_id,
            property_id=property_id,
            asset_id=asset_id,
            title=title,
            description="Water is leaking from the ceiling in the lobby area.",
            priority=priority,
            status=status,
            sla_budget_minutes=480,
            sla_due_at=now + timedelta(days=2),
            sla_at_risk_at=now + timedelta(days=1),
        )
        if created_at:
            req.created_at = created_at
        db.add(req)
        await db.flush()
        if technician_profile_id and status in _ASSIGNED:
            start = datetime(2031, 1, 1, 9, tzinfo=UTC) + timedelta(days=next(_slot))
            db.add(
                Assignment(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    service_request_id=req.id,
                    technician_profile_id=technician_profile_id,
                    start_at=start,
                    end_at=start + timedelta(hours=2),
                    timezone="Asia/Bishkek",
                    status=_ASSIGNED[status],
                )
            )
        if status == RequestStatus.IN_PROGRESS and photo:
            db.add(
                EvidenceFile(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    service_request_id=req.id,
                    uploaded_by_id=customer_id,
                    kind=FileKind.COMPLETION_PHOTO,
                    original_name="image",
                    storage_key=f"{org_id}/{uuid.uuid4()}.png",
                    content_type="image/png",
                    size_bytes=10,
                    sha256="0" * 64,
                )
            )
        await db.commit()
        return req.id


@dataclass
class World:
    org: uuid.UUID
    admin: Session
    dispatcher: Session
    customer: Session
    customer2: Session
    tech: Session
    tech2: Session
    customer_id: uuid.UUID
    customer2_id: uuid.UUID
    tech_user_id: uuid.UUID
    tech_profile: uuid.UUID
    tech2_profile: uuid.UUID
    property_id: uuid.UUID
    category_id: uuid.UUID

    def sessions(self) -> dict[Role, Session]:
        return {
            Role.ORG_ADMIN: self.admin,
            Role.DISPATCHER: self.dispatcher,
            Role.CUSTOMER: self.customer,
            Role.TECHNICIAN: self.tech,
        }


async def build_world(client: AsyncClient, name: str = "World") -> World:
    org = await make_org(name)
    await make_staff(org, f"admin@{name.lower()}.example.com", Role.ORG_ADMIN)
    await make_staff(org, f"disp@{name.lower()}.example.com", Role.DISPATCHER)
    customer_id = await make_staff(org, f"cust@{name.lower()}.example.com", Role.CUSTOMER)
    customer2_id = await make_staff(org, f"cust2@{name.lower()}.example.com", Role.CUSTOMER)
    tech_user, tech_profile = await make_technician(org, f"tech@{name.lower()}.example.com")
    _, tech2_profile = await make_technician(org, f"tech2@{name.lower()}.example.com")
    prop = await make_property(org, "Main plaza", (customer_id,))
    category = await make_category(org, "General repair")
    return World(
        org=org,
        admin=await login(client, f"admin@{name.lower()}.example.com"),
        dispatcher=await login(client, f"disp@{name.lower()}.example.com"),
        customer=await login(client, f"cust@{name.lower()}.example.com"),
        customer2=await login(client, f"cust2@{name.lower()}.example.com"),
        tech=await login(client, f"tech@{name.lower()}.example.com"),
        tech2=await login(client, f"tech2@{name.lower()}.example.com"),
        customer_id=customer_id,
        customer2_id=customer2_id,
        tech_user_id=tech_user,
        tech_profile=tech_profile,
        tech2_profile=tech2_profile,
        property_id=prop,
        category_id=category,
    )


# ------------------------------------------------------------------ scheduling helpers -----
from datetime import time as _time  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

from app.models import (  # noqa: E402
    CategoryRequiredSkill,
    Skill,
    TechnicianAvailability,
    TechnicianSkill,
    TechnicianTimeOff,
)

BISHKEK = ZoneInfo("Asia/Bishkek")


def local_dt(weekday: int, hour: int, minute: int = 0, week: int = 2) -> datetime:
    """A future Bishkek-local instant (UTC): ``weekday`` 0=Mon of the week ``week`` weeks ahead."""
    today = datetime.now(UTC).astimezone(BISHKEK).date()
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7) + timedelta(weeks=week - 1)
    day = monday + timedelta(days=weekday)
    return datetime.combine(day, _time(hour, minute), tzinfo=BISHKEK).astimezone(UTC)


async def make_skill(org_id: uuid.UUID, name: str) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        skill = Skill(id=uuid.uuid4(), organization_id=org_id, name=name)
        db.add(skill)
        await db.commit()
        return skill.id


async def link_category_skill(
    org_id: uuid.UUID, category_id: uuid.UUID, skill_id: uuid.UUID
) -> None:
    async with AsyncSessionLocal() as db:
        db.add(
            CategoryRequiredSkill(
                organization_id=org_id, category_id=category_id, skill_id=skill_id
            )
        )
        await db.commit()


async def give_skill(org_id: uuid.UUID, profile_id: uuid.UUID, skill_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        db.add(
            TechnicianSkill(
                organization_id=org_id, technician_profile_id=profile_id, skill_id=skill_id
            )
        )
        await db.commit()


async def set_weekly(
    org_id: uuid.UUID, profile_id: uuid.UUID, days=range(5), start=(9, 0), end=(18, 0)
) -> None:
    async with AsyncSessionLocal() as db:
        for d in days:
            db.add(
                TechnicianAvailability(
                    organization_id=org_id,
                    technician_profile_id=profile_id,
                    weekday=d,
                    start_time=_time(*start),
                    end_time=_time(*end),
                )
            )
        await db.commit()


async def add_time_off(
    org_id: uuid.UUID, profile_id: uuid.UUID, start: datetime, end: datetime
) -> None:
    async with AsyncSessionLocal() as db:
        db.add(
            TechnicianTimeOff(
                organization_id=org_id, technician_profile_id=profile_id, start_at=start, end_at=end
            )
        )
        await db.commit()


@dataclass
class Sched:
    world: World
    skill_id: uuid.UUID

    def __getattr__(self, name):
        return getattr(self.world, name)


async def build_sched(client: AsyncClient, name: str = "Sched") -> Sched:
    """A world where the category needs the HVAC skill and both technicians work Mon-Fri 9-18."""
    w = await build_world(client, name)
    skill = await make_skill(w.org, "HVAC")
    await link_category_skill(w.org, w.category_id, skill)
    for profile in (w.tech_profile, w.tech2_profile):
        await give_skill(w.org, profile, skill)
        await set_weekly(w.org, profile)
    return Sched(w, skill)


async def triaged_request(w: "World | Sched", **kw) -> uuid.UUID:
    return await make_request_in_state(
        w.org,
        w.customer_id,
        RequestStatus.TRIAGED,
        category_id=w.category_id,
        property_id=w.property_id,
        **kw,
    )

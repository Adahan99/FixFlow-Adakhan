"""Test data helpers that write straight to the test database."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import (
    AuditEvent,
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

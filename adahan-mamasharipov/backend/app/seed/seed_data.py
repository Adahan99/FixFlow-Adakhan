"""Deterministic DEMO-ONLY seed data (SEED-04). Passwords here are disposable demo credentials.

Re-running is safe: every row has a stable uuid5 id and is inserted only if missing.
The data set is extended in a later phase to the volumes required by SEED-01..03.
"""

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.models import (
    Organization,
    OrganizationMembership,
    Property,
    PropertyCustomer,
    Role,
    ServiceCategory,
    TechnicianProfile,
    User,
)

NAMESPACE = uuid.UUID("5f1e0d0c-0000-4000-8000-00000000f1f1")
DEMO_PASSWORD = "Demo-Pass-123!"  # demo-only, never a real credential


def sid(name: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, name)


ORG_A = sid("org:apex")
ORG_B = sid("org:prime")

USERS = {
    "admin@apex.example.com": ("Alice Admin", [(ORG_A, Role.ORG_ADMIN)]),
    "dispatcher@apex.example.com": ("Dan Dispatcher", [(ORG_A, Role.DISPATCHER)]),
    "customer@apex.example.com": ("Carol Customer", [(ORG_A, Role.CUSTOMER)]),
    "tech@apex.example.com": ("Tom Technician", [(ORG_A, Role.TECHNICIAN)]),
    "admin@prime.example.com": ("Bob Admin", [(ORG_B, Role.ORG_ADMIN)]),
    # One user in both organizations with different roles (SEED-03).
    "cross@example.com": ("Chris Cross", [(ORG_A, Role.CUSTOMER), (ORG_B, Role.DISPATCHER)]),
}


async def _ensure(db: AsyncSession, model, row_id: uuid.UUID, **values):
    existing = await db.get(model, row_id)
    if existing is None:
        existing = model(id=row_id, **values)
        db.add(existing)
        await db.flush()
    return existing


async def seed(db: AsyncSession) -> None:
    await _ensure(db, Organization, ORG_A, name="Apex Facility Services")
    await _ensure(db, Organization, ORG_B, name="Prime Tech Maintenance")
    password_hash = hash_password(DEMO_PASSWORD)

    ids: dict[str, uuid.UUID] = {}
    for email, (full_name, memberships) in USERS.items():
        user = await _ensure(
            db,
            User,
            sid(f"user:{email}"),
            email=email,
            full_name=full_name,
            password_hash=password_hash,
        )
        ids[email] = user.id
        for org_id, role in memberships:
            await _ensure(
                db,
                OrganizationMembership,
                sid(f"membership:{email}:{org_id}"),
                organization_id=org_id,
                user_id=user.id,
                role=role,
            )

    await _ensure(
        db,
        TechnicianProfile,
        sid("tech-profile:tech@apex.example.com"),
        organization_id=ORG_A,
        user_id=ids["tech@apex.example.com"],
    )
    for name, minutes in (("HVAC repair", 90), ("Electrical", 60)):
        await _ensure(
            db,
            ServiceCategory,
            sid(f"category:{ORG_A}:{name}"),
            organization_id=ORG_A,
            name=name,
            standard_duration_minutes=minutes,
        )
    prop = await _ensure(
        db,
        Property,
        sid("property:apex:plaza"),
        organization_id=ORG_A,
        name="Downtown Plaza",
        address="104 Chuy Avenue, Bishkek",
    )
    await _ensure(
        db,
        PropertyCustomer,
        sid("property-customer:plaza:carol"),
        organization_id=ORG_A,
        property_id=prop.id,
        user_id=ids["customer@apex.example.com"],
    )
    await db.commit()


async def main() -> None:
    async with AsyncSessionLocal() as db:
        await seed(db)
    await engine.dispose()
    print("Seed complete (demo-only data).")


if __name__ == "__main__":
    asyncio.run(main())

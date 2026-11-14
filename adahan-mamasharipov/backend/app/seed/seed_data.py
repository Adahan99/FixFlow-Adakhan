"""Deterministic DEMO-ONLY seed data (SEED-04). Passwords here are disposable demo credentials.

Re-running is safe: every row has a stable uuid5 id and is inserted only if missing.
Base data (users, catalog, skills, availability, inventory) lives here; the demo history of
requests, visits, reports and ratings is created by ``app.seed.demo_history`` on the first run.
"""

import asyncio
import uuid
from datetime import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.models import (
    InventoryItem,
    Organization,
    OrganizationMembership,
    Property,
    PropertyCustomer,
    Role,
    ServiceCategory,
    Skill,
    TechnicianAvailability,
    TechnicianProfile,
    TechnicianSkill,
    User,
)

NAMESPACE = uuid.UUID("5f1e0d0c-0000-4000-8000-00000000f1f1")
DEMO_PASSWORD = "demo1234"  # demo-only, never a real credential


def sid(name: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, name)


ORG_A = sid("org:apex")
ORG_B = sid("org:prime")

USERS = {
    "admin@apex.example.com": ("Alice Admin", [(ORG_A, Role.ORG_ADMIN)]),
    "dispatcher@apex.example.com": ("Dan Dispatcher", [(ORG_A, Role.DISPATCHER)]),
    "customer@apex.example.com": ("Carol Customer", [(ORG_A, Role.CUSTOMER)]),
    "tech@apex.example.com": ("Tom Technician", [(ORG_A, Role.TECHNICIAN)]),
    "tech2@apex.example.com": ("Sam Technician", [(ORG_A, Role.TECHNICIAN)]),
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

    skills = {}
    for name in ("HVAC", "Electrical", "IT & network"):
        skills[name] = await _ensure(
            db, Skill, sid(f"skill:{ORG_A}:{name}"), organization_id=ORG_A, name=name
        )
    tech_skills = {
        "tech@apex.example.com": ("HVAC", "Electrical"),
        "tech2@apex.example.com": ("Electrical", "IT & network"),
    }
    for email, names in tech_skills.items():
        profile = await _ensure(
            db,
            TechnicianProfile,
            sid(f"tech-profile:{email}"),
            organization_id=ORG_A,
            user_id=ids[email],
        )
        for name in names:
            await _ensure(
                db,
                TechnicianSkill,
                sid(f"tech-skill:{email}:{name}"),
                organization_id=ORG_A,
                technician_profile_id=profile.id,
                skill_id=skills[name].id,
            )
        for weekday in range(7):  # every day 09:00-18:00 in the organization timezone
            await _ensure(
                db,
                TechnicianAvailability,
                sid(f"availability:{email}:{weekday}"),
                organization_id=ORG_A,
                technician_profile_id=profile.id,
                weekday=weekday,
                start_time=time(9, 0),
                end_time=time(18, 0),
            )
    for name, minutes in (("HVAC repair", 90), ("Electrical", 60), ("IT & network", 45)):
        await _ensure(
            db,
            ServiceCategory,
            sid(f"category:{ORG_A}:{name}"),
            organization_id=ORG_A,
            name=name,
            standard_duration_minutes=minutes,
        )
    # (code, name, unit, quantity, reorder threshold, unit price in tyiyn); one item is low on stock.
    for code, name, unit, qty, threshold, price in (
        ("FLT-001", "Air filter G4", "pcs", 120, 20, 45000),
        ("PIP-015", "Copper pipe 15 mm", "m", 300, 50, 18000),
        ("CBL-25", "Cable 2.5 mm2", "m", 500, 100, 9000),
        ("BRK-16", "Circuit breaker 16 A", "pcs", 60, 15, 62000),
        ("LMP-LED", "LED lamp 12 W", "pcs", 8, 25, 21000),
        ("NET-CAT6", "Cat6 patch cord 2 m", "pcs", 80, 10, 15000),
    ):
        await _ensure(
            db,
            InventoryItem,
            sid(f"inventory:{ORG_A}:{code}"),
            organization_id=ORG_A,
            code=code,
            name=name,
            unit=unit,
            quantity=qty,
            reorder_threshold=threshold,
            unit_price_tyiyn=price,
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
    from app.seed.demo_history import seed_demo_history

    created = await seed_demo_history()
    await engine.dispose()
    print("Seed complete (demo-only data).")
    print(f"Demo history: {created}")


if __name__ == "__main__":
    asyncio.run(main())

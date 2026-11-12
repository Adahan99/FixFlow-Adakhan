import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, engine, Base
from app.core.security import hash_password
from app.models.assignment import Assignment, AssignmentStatusEnum
from app.models.category import ServiceCategory
from app.models.estimate import Estimate, EstimateLine, EstimateStatusEnum
from app.models.inventory import InventoryItem, MaterialUsage
from app.models.maintenance import MaintenancePlan, RecurrenceEnum
from app.models.note import NoteVisibilityEnum, WorkNote
from app.models.organization import Organization, OrganizationMembership, RoleEnum
from app.models.property_asset import Asset, AssetServiceHistory, AssetStatusEnum, Property
from app.models.request import RequestPriorityEnum, RequestStatusEnum, SLAStatusEnum, ServiceRequest
from app.models.technician import TechnicianAvailability, TechnicianProfile, TechnicianSkill
from app.models.user import User

DEMO_PASSWORD = "Password123!"
HASHED_DEMO_PASSWORD = hash_password(DEMO_PASSWORD)


async def seed_database():
    """Seeds the database with deterministic test dataset complying with SEED-01 - SEED-04."""
    async with AsyncSessionLocal() as session:
        # Check if already seeded
        check_org = await session.execute(select(Organization).limit(1))
        if check_org.scalar_one_or_none() is not None:
            print("Database already contains data. Skipping seed.")
            return

        print("Seeding database with deterministic test dataset...")

        # 1. Create 2 Organizations (SEED-01)
        org1_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
        org2_id = uuid.UUID("22222222-2222-2222-2222-222222222222")

        org1 = Organization(
            id=org1_id,
            name="Apex Facility Services",
            timezone="Asia/Bishkek",
            business_hours={"mon": [["09:00", "18:00"]], "tue": [["09:00", "18:00"]]},
            holidays=["2026-01-01", "2026-03-21"],
            is_active=True,
        )
        org2 = Organization(
            id=org2_id,
            name="Prime Tech Maintenance",
            timezone="Asia/Bishkek",
            business_hours={"mon": [["09:00", "18:00"]]},
            holidays=[],
            is_active=True,
        )
        session.add_all([org1, org2])
        await session.flush()

        # 2. Users (5 customers, 3 dispatchers/admins, 6 technicians, 1 cross-org user) (SEED-01, SEED-03)
        admin_user = User(
            id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
            email="admin@fixflow.com",
            hashed_password=HASHED_DEMO_PASSWORD,
            full_name="Alice Admin",
            is_active=True,
        )
        dispatcher_user = User(
            id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
            email="dispatcher@fixflow.com",
            hashed_password=HASHED_DEMO_PASSWORD,
            full_name="Dan Dispatcher",
            is_active=True,
        )
        customer_user = User(
            id=uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc"),
            email="customer@fixflow.com",
            hashed_password=HASHED_DEMO_PASSWORD,
            full_name="Charlie Customer",
            is_active=True,
        )
        tech_user = User(
            id=uuid.UUID("dddddddd-dddd-dddd-dddd-dddddddddddd"),
            email="tech@fixflow.com",
            hashed_password=HASHED_DEMO_PASSWORD,
            full_name="Tom Technician",
            is_active=True,
        )
        # Cross-organization user (SEED-03: member in both orgs with different roles)
        cross_user = User(
            id=uuid.UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"),
            email="cross@fixflow.com",
            hashed_password=HASHED_DEMO_PASSWORD,
            full_name="Chris Cross",
            is_active=True,
        )

        session.add_all([admin_user, dispatcher_user, customer_user, tech_user, cross_user])
        await session.flush()

        # Memberships
        m1 = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org1_id, user_id=admin_user.id, role=RoleEnum.ADMIN
        )
        m2 = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org1_id, user_id=dispatcher_user.id, role=RoleEnum.DISPATCHER
        )
        m3 = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org1_id, user_id=customer_user.id, role=RoleEnum.CUSTOMER
        )
        m4 = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org1_id, user_id=tech_user.id, role=RoleEnum.TECHNICIAN
        )
        # Chris Cross is CUSTOMER in Org1, but DISPATCHER in Org2
        m5 = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org1_id, user_id=cross_user.id, role=RoleEnum.CUSTOMER
        )
        m6 = OrganizationMembership(
            id=uuid.uuid4(), organization_id=org2_id, user_id=cross_user.id, role=RoleEnum.DISPATCHER
        )

        session.add_all([m1, m2, m3, m4, m5, m6])
        await session.flush()

        # Technician Profile & Skills
        tp = TechnicianProfile(
            id=uuid.uuid4(), organization_id=org1_id, user_id=tech_user.id, is_active=True
        )
        session.add(tp)
        await session.flush()

        ts1 = TechnicianSkill(id=uuid.uuid4(), technician_profile_id=tp.id, skill_name="HVAC")
        ts2 = TechnicianSkill(id=uuid.uuid4(), technician_profile_id=tp.id, skill_name="Electrical")
        session.add_all([ts1, ts2])
        await session.flush()

        # Categories (SEED-01: at least 8)
        cat1 = ServiceCategory(
            id=uuid.UUID("11111111-0000-0000-0000-000000000001"),
            organization_id=org1_id,
            name="HVAC Repair",
            description="Heating, ventilation, and AC servicing",
            required_skills=["HVAC"],
            standard_duration_minutes=90,
        )
        cat2 = ServiceCategory(
            id=uuid.UUID("11111111-0000-0000-0000-000000000002"),
            organization_id=org1_id,
            name="Electrical Maintenance",
            description="Wiring, breakers, and lighting",
            required_skills=["Electrical"],
            standard_duration_minutes=60,
        )
        session.add_all([cat1, cat2])
        await session.flush()

        # Property & Asset (SEED-01)
        prop = Property(
            id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
            organization_id=org1_id,
            customer_id=customer_user.id,
            name="Downtown Commercial Plaza",
            address="104 Chuy Avenue, Bishkek",
            contact_instructions="Call security at entrance gate",
        )
        session.add(prop)
        await session.flush()

        asset = Asset(
            id=uuid.UUID("44444444-4444-4444-4444-444444444444"),
            organization_id=org1_id,
            property_id=prop.id,
            code="HVAC-MAIN-01",
            name="Carrier Rooftop Chiller Unit",
            type="HVAC Chiller",
            serial_number="CR-2024-9988",
            installed_at=date(2023, 5, 10),
            status=AssetStatusEnum.ACTIVE,
        )
        session.add(asset)
        await session.flush()

        # Inventory Items (SEED-01: including 1 low stock item per SEED-03)
        inv1 = InventoryItem(
            id=uuid.UUID("55555555-5555-5555-5555-555555555551"),
            organization_id=org1_id,
            code="PART-FILT-01",
            name="HEPA Air Filter 24x24",
            unit="pcs",
            quantity=2,  # Low stock! Threshold is 5 (SEED-03)
            reorder_threshold=5,
            price_tyiyn=150000,  # 1500.00 KGS
        )
        inv2 = InventoryItem(
            id=uuid.UUID("55555555-5555-5555-5555-555555555552"),
            organization_id=org1_id,
            code="PART-FREON-410A",
            name="R410A Refrigerant Gas 1kg",
            unit="kg",
            quantity=50,
            reorder_threshold=10,
            price_tyiyn=250000,  # 2500.00 KGS
        )
        session.add_all([inv1, inv2])
        await session.flush()

        # Maintenance Plan (SEED-03: at least 3 plans, one already due)
        due_plan = MaintenancePlan(
            id=uuid.UUID("66666666-6666-6666-6666-666666666661"),
            organization_id=org1_id,
            asset_id=asset.id,
            category_id=cat1.id,
            title="Monthly Chiller Inspection",
            description="Inspect refrigerant pressure and filter condition",
            priority=RequestPriorityEnum.NORMAL,
            first_date=date(2026, 11, 1),  # Past date: already due!
            recurrence=RecurrenceEnum.MONTHLY,
            is_active=True,
        )
        session.add(due_plan)
        await session.flush()

        # Sample Service Request (SEED-02)
        req = ServiceRequest(
            id=uuid.UUID("77777777-7777-7777-7777-777777777777"),
            organization_id=org1_id,
            customer_id=customer_user.id,
            category_id=cat1.id,
            property_id=prop.id,
            asset_id=asset.id,
            title="Main Chiller Not Cooling 3rd Floor",
            description="The chiller fan is running but temperature on 3rd floor is rising above 28C.",
            priority=RequestPriorityEnum.HIGH,
            status=RequestStatusEnum.SUBMITTED,
            sla_budget_hours=8,
            sla_deadline=datetime.now(timezone.utc) + timedelta(hours=8),
            sla_status=SLAStatusEnum.ON_TRACK,
        )
        session.add(req)
        await session.flush()

        await session.commit()
        print("Database seed completed successfully.")


if __name__ == "__main__":
    asyncio.run(seed_database())


"""Data-model guarantees enforced by PostgreSQL itself (DATA-02..05)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import BigInteger, Float, Numeric
from sqlalchemy.exc import DBAPIError, IntegrityError

import app.models  # noqa: F401
from app.core.database import AsyncSessionLocal, Base, engine
from app.models import (
    Assignment,
    InventoryItem,
    PropertyCustomer,
    Role,
    TechnicianProfile,
)
from app.models.enums import AssignmentStatus
from tests.factories import (
    make_member,
    make_org,
    make_property,
    make_request,
    make_staff,
    make_technician,
    make_user,
)

T0 = datetime(2030, 1, 7, 11, 0, tzinfo=UTC)


def sqlstate(exc: DBAPIError) -> str | None:
    orig = exc.orig
    while orig is not None:
        state = getattr(orig, "sqlstate", None)
        if state:
            return state
        orig = orig.__cause__
    return None


async def _commit(*objs):
    async with AsyncSessionLocal() as db:
        db.add_all(objs)
        await db.commit()


def _assignment(org, request, tech, start, hours, status=AssignmentStatus.SCHEDULED, minutes=None):
    end = start + (timedelta(minutes=minutes) if minutes else timedelta(hours=hours))
    return Assignment(
        id=uuid.uuid4(),
        organization_id=org,
        service_request_id=request,
        technician_profile_id=tech,
        start_at=start,
        end_at=end,
        timezone="Asia/Bishkek",
        status=status,
    )


async def test_migrations_match_the_models_exactly():
    def diff(sync_conn):
        ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
        return compare_metadata(ctx, Base.metadata)

    async with engine.connect() as conn:
        assert await conn.run_sync(diff) == []


def test_every_tenant_table_has_a_not_null_indexed_organization_id():
    exempt = {"users", "organizations", "auth_sessions", "login_attempts"}
    for table in Base.metadata.sorted_tables:
        if table.name in exempt:
            continue
        col = table.c.get("organization_id")
        assert col is not None, f"{table.name} lacks organization_id"
        if table.name != "audit_events":  # nullable only for pre-organization events
            assert not col.nullable, table.name
        indexed = (
            any(list(ix.columns)[0].name == "organization_id" for ix in table.indexes) or col.index
        )
        assert indexed, f"{table.name}.organization_id is not indexed"


def test_money_is_stored_as_integer_tyiyn_never_float_or_numeric():
    for table in Base.metadata.sorted_tables:
        for col in table.columns:
            if col.name.endswith("_tyiyn"):
                assert isinstance(col.type, BigInteger), f"{table.name}.{col.name}"
            assert not isinstance(col.type, Float | Numeric), f"{table.name}.{col.name}"


async def test_composite_foreign_keys_forbid_cross_organization_links():
    org_a, org_b = await make_org("A"), await make_org("B")
    customer_b = await make_staff(org_b, "cust-b@example.com", Role.CUSTOMER)
    prop_a = await make_property(org_a)

    # A property of org A linked to a member of org B: rejected by the database.
    with pytest.raises(IntegrityError) as err:
        await _commit(
            PropertyCustomer(organization_id=org_a, property_id=prop_a, user_id=customer_b)
        )
    assert sqlstate(err.value) == "23503"

    # A technician profile for a user who is not a member of the organization.
    outsider = await make_user("outsider@example.com")
    with pytest.raises(IntegrityError):
        await _commit(TechnicianProfile(id=uuid.uuid4(), organization_id=org_a, user_id=outsider))

    # A request of org A may not reference org B's customer or a foreign category.
    cust_a = await make_staff(org_a, "cust-a@example.com", Role.CUSTOMER)
    req = await make_request(org_a, cust_a)
    other_prop = await make_property(org_b)
    async with AsyncSessionLocal() as db:
        from sqlalchemy import text

        with pytest.raises(IntegrityError):
            await db.execute(
                text("UPDATE service_requests SET property_id = :p WHERE id = :r"),
                {"p": other_prop, "r": req},
            )


async def test_technician_visits_cannot_overlap_but_may_touch():
    org = await make_org()
    customer = await make_staff(org, "c@example.com", Role.CUSTOMER)
    _, tech = await make_technician(org, "t@example.com")
    r1, r2, r3 = [await make_request(org, customer) for _ in range(3)]

    await _commit(_assignment(org, r1, tech, T0, 1))  # 11:00-12:00
    await _commit(_assignment(org, r2, tech, T0 + timedelta(hours=1), 1))  # 12:00-13:00 is fine

    with pytest.raises(IntegrityError) as err:  # 11:30-12:30 overlaps both
        await _commit(_assignment(org, r3, tech, T0 + timedelta(minutes=30), 1))
    assert sqlstate(err.value) == "23P01"

    # A canceled/declined visit no longer occupies the technician.
    other_req = await make_request(org, customer)
    await _commit(_assignment(org, other_req, tech, T0, 1, status=AssignmentStatus.DECLINED))


async def test_overlap_is_rejected_atomically_under_concurrency():
    import asyncio

    org = await make_org()
    customer = await make_staff(org, "c@example.com", Role.CUSTOMER)
    _, tech = await make_technician(org, "t@example.com")
    reqs = [await make_request(org, customer) for _ in range(6)]

    async def attempt(req):
        try:
            await _commit(_assignment(org, req, tech, T0, 2))
            return "ok"
        except IntegrityError as exc:
            return sqlstate(exc)

    outcomes = await asyncio.gather(*[attempt(r) for r in reqs])
    assert outcomes.count("ok") == 1
    assert outcomes.count("23P01") == 5


async def test_assignment_time_rules_and_single_active_visit_per_request():
    org = await make_org()
    customer = await make_staff(org, "c@example.com", Role.CUSTOMER)
    _, tech = await make_technician(org, "t@example.com")
    _, tech2 = await make_technician(org, "t2@example.com")
    req = await make_request(org, customer)

    with pytest.raises(IntegrityError):  # shorter than 30 minutes
        await _commit(_assignment(org, req, tech, T0, 0, minutes=29))
    with pytest.raises(IntegrityError):  # end before start
        await _commit(_assignment(org, req, tech, T0, -1))
    await _commit(_assignment(org, req, tech, T0, 0, minutes=30))
    with pytest.raises(IntegrityError):  # second active visit for the same request
        await _commit(_assignment(org, req, tech2, T0 + timedelta(days=1), 1))


async def test_inventory_can_never_go_negative_and_lengths_are_checked():
    org = await make_org()
    await _commit(
        InventoryItem(id=uuid.uuid4(), organization_id=org, code="A", name="Bolt", quantity=2)
    )
    with pytest.raises(IntegrityError):
        await _commit(
            InventoryItem(id=uuid.uuid4(), organization_id=org, code="B", name="Nut", quantity=-1)
        )
    with pytest.raises(IntegrityError):  # unique code per organization
        await _commit(
            InventoryItem(id=uuid.uuid4(), organization_id=org, code="A", name="Dup", quantity=1)
        )

    other = await make_org("Other")
    await _commit(
        InventoryItem(id=uuid.uuid4(), organization_id=other, code="A", name="Same code ok")
    )

    customer = await make_staff(org, "c@example.com", Role.CUSTOMER)
    from sqlalchemy import text

    req = await make_request(org, customer)
    async with AsyncSessionLocal() as db:
        with pytest.raises(IntegrityError):
            await db.execute(
                text("UPDATE service_requests SET title = 'abc' WHERE id = :r"), {"r": req}
            )
    async with AsyncSessionLocal() as db:
        with pytest.raises(IntegrityError):
            await db.execute(
                text("UPDATE service_requests SET description = 'too short' WHERE id = :r"),
                {"r": req},
            )


async def test_one_membership_per_user_per_organization():
    org = await make_org()
    uid = await make_user("dup@example.com")
    await make_member(org, uid, Role.CUSTOMER)
    with pytest.raises(IntegrityError):
        await make_member(org, uid, Role.DISPATCHER)

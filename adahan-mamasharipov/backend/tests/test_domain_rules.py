import uuid
from datetime import datetime, timedelta, timezone
import pytest

from app.core.exceptions import BusinessLogicError
from app.models.organization import RoleEnum
from app.models.request import RequestPriorityEnum, RequestStatusEnum, ServiceRequest
from app.services.inventory_service import compute_payload_hash
from app.services.sla_service import BUDGET_HOURS, calculate_working_deadline
from app.services.state_machine import VALID_TRANSITIONS, transition_service_request


def test_sla_working_hours_standard_weekday():
    # Thursday 10:00 Bishkek (UTC 04:00)
    # 4 working hours -> should be 14:00 Bishkek (UTC 08:00) same day
    start_utc = datetime(2026, 11, 12, 4, 0, tzinfo=timezone.utc)
    deadline = calculate_working_deadline(start_utc, budget_working_hours=4, tz_str="Asia/Bishkek")
    assert deadline == datetime(2026, 11, 12, 8, 0, tzinfo=timezone.utc)


def test_sla_working_hours_skips_weekend():
    # Friday 17:00 Bishkek (UTC 11:00) -> 1 working hour left today (until 18:00)
    # High priority = 8 hours budget
    # 1h on Friday + skips Sat/Sun + 7h on Monday (09:00 + 7h = 16:00 Bishkek / UTC 10:00)
    start_utc = datetime(2026, 11, 13, 11, 0, tzinfo=timezone.utc)
    deadline = calculate_working_deadline(start_utc, budget_working_hours=8, tz_str="Asia/Bishkek")
    assert deadline == datetime(2026, 11, 16, 10, 0, tzinfo=timezone.utc)


def test_sla_working_hours_skips_holiday():
    # Wednesday 15:00 Bishkek (UTC 09:00) -> 3 hours left
    # Thursday is holiday 2026-11-12
    # 8 hours budget: 3h Wed + skips Thu (holiday) + 5h Fri (09:00 + 5h = 14:00 Bishkek / UTC 08:00)
    start_utc = datetime(2026, 11, 11, 9, 0, tzinfo=timezone.utc)
    deadline = calculate_working_deadline(
        start_utc,
        budget_working_hours=8,
        tz_str="Asia/Bishkek",
        holidays=["2026-11-12"],
    )
    assert deadline == datetime(2026, 11, 13, 8, 0, tzinfo=timezone.utc)


def test_valid_transitions_map():
    # Ensure terminal states have no outgoing transitions
    assert VALID_TRANSITIONS[RequestStatusEnum.CLOSED] == []
    assert VALID_TRANSITIONS[RequestStatusEnum.CANCELED] == []

    # Ensure SUBMITTED can only go to TRIAGED or CANCELED (LIFE-01)
    assert set(VALID_TRANSITIONS[RequestStatusEnum.SUBMITTED]) == {
        RequestStatusEnum.TRIAGED,
        RequestStatusEnum.CANCELED,
    }


def test_idempotency_payload_hash_consistency():
    req_id = uuid.uuid4()
    item_id = uuid.uuid4()
    h1 = compute_payload_hash(req_id, item_id, 5)
    h2 = compute_payload_hash(req_id, item_id, 5)
    h3 = compute_payload_hash(req_id, item_id, 6)

    assert h1 == h2  # Same payload -> same hash
    assert h1 != h3  # Different qty -> mismatch hash (triggers 409)


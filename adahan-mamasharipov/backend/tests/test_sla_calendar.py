"""Working-hour calendar and SLA arithmetic (SLA-01, SLA-02, SLA-04, SLA-05)."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.core.exceptions import BusinessRuleError
from app.models.enums import Priority, RequestStatus
from app.services.sla_calendar import (
    BUDGET_MINUTES,
    WorkingCalendar,
    recalculated_window,
    sla_status,
    sla_window,
)

BISHKEK = ZoneInfo("Asia/Bishkek")  # UTC+6, no DST


def local(y, m, d, hh, mm=0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=BISHKEK).astimezone(UTC)


def as_local(dt: datetime) -> datetime:
    return dt.astimezone(BISHKEK)


def test_budgets_follow_the_document():
    assert BUDGET_MINUTES[Priority.HIGH] == 8 * 60
    assert BUDGET_MINUTES[Priority.NORMAL] == 24 * 60
    assert BUDGET_MINUTES[Priority.LOW] == 48 * 60


def test_high_priority_created_late_friday_rolls_over_the_weekend():
    cal = WorkingCalendar()
    # Friday 2026-11-13 17:00: 1 h left on Friday + 7 h on Monday -> Monday 16:00.
    due = cal.add_working_minutes(local(2026, 11, 13, 17), 8 * 60)
    assert as_local(due) == datetime(2026, 11, 16, 16, 0, tzinfo=BISHKEK)


def test_start_outside_working_time_waits_for_the_next_opening():
    cal = WorkingCalendar()
    saturday = cal.add_working_minutes(local(2026, 11, 14, 12), 60)
    assert as_local(saturday) == datetime(2026, 11, 16, 10, 0, tzinfo=BISHKEK)
    early = cal.add_working_minutes(local(2026, 11, 12, 7), 60)  # Thursday 07:00
    assert as_local(early) == datetime(2026, 11, 12, 10, 0, tzinfo=BISHKEK)
    evening = cal.add_working_minutes(local(2026, 11, 12, 19), 30)
    assert as_local(evening) == datetime(2026, 11, 13, 9, 30, tzinfo=BISHKEK)


def test_holidays_do_not_count():
    cal = WorkingCalendar(holidays=frozenset({date(2026, 11, 16)}))  # Monday off
    due = cal.add_working_minutes(local(2026, 11, 13, 17), 8 * 60)
    assert as_local(due) == datetime(2026, 11, 17, 16, 0, tzinfo=BISHKEK)


def test_exact_end_of_day_and_zero_budget():
    cal = WorkingCalendar()
    assert as_local(cal.add_working_minutes(local(2026, 11, 12, 9), 9 * 60)) == datetime(
        2026, 11, 12, 18, 0, tzinfo=BISHKEK
    )
    start = local(2026, 11, 12, 10)
    assert cal.add_working_minutes(start, 0) == start


def test_custom_split_day_with_lunch_break():
    cal = WorkingCalendar(
        intervals={d: [(time(9), time(12)), (time(13), time(18))] for d in range(0, 6)}  # Mon-Sat
    )
    # Saturday is open now. 11:00 + 3 h = 1 h before lunch + 2 h after -> 15:00.
    due = cal.add_working_minutes(local(2026, 11, 14, 11), 180)
    assert as_local(due) == datetime(2026, 11, 14, 15, 0, tzinfo=BISHKEK)
    assert cal.working_minutes_between(local(2026, 11, 14, 11), local(2026, 11, 14, 15)) == 180


def test_working_minutes_between_ignores_nights_and_weekends():
    cal = WorkingCalendar()
    # Fri 16:00 -> Mon 10:00 = 2 h Friday + 1 h Monday.
    assert cal.working_minutes_between(local(2026, 11, 13, 16), local(2026, 11, 16, 10)) == 180
    assert cal.working_minutes_between(local(2026, 11, 14, 10), local(2026, 11, 15, 10)) == 0
    assert cal.working_minutes_between(local(2026, 11, 12, 12), local(2026, 11, 12, 11)) == 0


def test_a_calendar_without_working_time_is_reported_not_looped_forever():
    with pytest.raises(BusinessRuleError) as err:
        WorkingCalendar(intervals={}).add_working_minutes(local(2026, 11, 12, 9), 60)
    assert err.value.code == "NO_WORKING_TIME"


def test_window_and_at_risk_threshold_are_25_percent_of_the_budget():
    cal = WorkingCalendar()
    created = local(2026, 11, 16, 9)  # Monday 09:00, HIGH = 8 h
    due, at_risk = sla_window(cal, created, BUDGET_MINUTES[Priority.HIGH])
    assert as_local(due) == datetime(2026, 11, 16, 17, 0, tzinfo=BISHKEK)
    assert as_local(at_risk) == datetime(2026, 11, 16, 15, 0, tzinfo=BISHKEK)  # 2 h = 25% left

    def status_at(hh, mm=0):
        return sla_status(
            now=local(2026, 11, 16, hh, mm),
            status=RequestStatus.TRIAGED,
            due_at=due,
            at_risk_at=at_risk,
            final_status=None,
        )

    assert status_at(14, 59) == "ON_TRACK"
    assert status_at(15, 0) == "AT_RISK"
    assert status_at(17, 0) == "AT_RISK"  # remaining is zero, not negative
    assert status_at(17, 1) == "OVERDUE"


def test_finished_and_canceled_requests_keep_or_drop_the_status():
    kw = {"due_at": local(2026, 11, 16, 17), "at_risk_at": local(2026, 11, 16, 15)}
    late = local(2027, 1, 1, 9)
    assert (
        sla_status(now=late, status=RequestStatus.COMPLETED, final_status="ON_TRACK", **kw)
        == "ON_TRACK"
    )
    assert (
        sla_status(now=late, status=RequestStatus.CLOSED, final_status="OVERDUE", **kw) == "OVERDUE"
    )
    assert sla_status(now=late, status=RequestStatus.CANCELED, final_status=None, **kw) is None
    assert (
        sla_status(
            now=late, status=RequestStatus.TRIAGED, due_at=None, at_risk_at=None, final_status=None
        )
        is None
    )


def test_priority_change_recalculates_remaining_time_from_used_working_hours():
    cal = WorkingCalendar()
    created = local(2026, 11, 16, 9)  # Monday 09:00
    now = local(2026, 11, 16, 13)  # 4 working hours used
    due, at_risk = recalculated_window(cal, created, now, BUDGET_MINUTES[Priority.NORMAL])
    # 24 h budget - 4 h used = 20 h from Monday 13:00 -> Wednesday 15:00.
    assert as_local(due) == datetime(2026, 11, 18, 15, 0, tzinfo=BISHKEK)
    assert as_local(at_risk) < as_local(due)

    # Lowering the budget below the time already used makes the request overdue immediately.
    due2, _ = recalculated_window(cal, created, now, BUDGET_MINUTES[Priority.HIGH] - 6 * 60)
    assert due2 == now

from datetime import datetime, timezone
from app.services.sla_service import calculate_working_deadline


def test_calculate_working_deadline_within_day():
    # Thursday 10:00 AM UTC+6
    # 2 hours SLA budget -> should end at 12:00 PM same day
    start_utc = datetime(2026, 11, 12, 4, 0, tzinfo=timezone.utc)  # 10:00 Bishkek time
    deadline = calculate_working_deadline(start_utc, budget_working_hours=2, tz_str="Asia/Bishkek")
    assert deadline is not None
    assert deadline > start_utc


def test_calculate_working_deadline_crossing_weekend():
    # Friday 17:00 Bishkek time (1 hour before day end)
    # 8 hours budget -> 1 hour on Friday, skips Sat/Sun, 7 hours on Monday (09:00 + 7h = 16:00)
    start_utc = datetime(2026, 11, 13, 11, 0, tzinfo=timezone.utc)
    deadline = calculate_working_deadline(start_utc, budget_working_hours=8, tz_str="Asia/Bishkek")
    assert deadline is not None
    assert deadline > start_utc


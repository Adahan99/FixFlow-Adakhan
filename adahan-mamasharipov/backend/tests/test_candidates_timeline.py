"""Candidate search (SCHED-05) and technician load timeline (SCHED-07)."""

from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete, update

from app.core.database import AsyncSessionLocal
from app.models import TechnicianAvailability, TechnicianProfile
from tests.factories import (
    add_time_off,
    build_sched,
    give_skill,
    local_dt,
    make_technician,
    set_weekly,
    triaged_request,
)
from tests.test_assignments_api import assign


def qs(start, end, extra=""):
    return f"start_at={quote(start.isoformat())}&end_at={quote(end.isoformat())}{extra}"


async def candidates(client, sched, rid, start, end, extra="", session=None):
    r = await client.get(
        f"/api/v1/requests/{rid}/candidates?{qs(start, end, extra)}",
        headers=(session or sched.dispatcher).h(sched.org),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _pool(client, sched):
    """tech (A) has a conflict, tech2 (B) is free but loaded, plus C no skill, D wrong day,
    E time off, F inactive."""
    org = sched.org
    names = {}
    c_user, c = await make_technician(org, "c-noskill@sched.example.com")
    await set_weekly(org, c)
    d_user, d = await make_technician(org, "d-tuesday@sched.example.com")
    await give_skill(org, d, sched.skill_id)
    await set_weekly(org, d, days=[1])
    e_user, e = await make_technician(org, "e-timeoff@sched.example.com")
    await give_skill(org, e, sched.skill_id)
    await set_weekly(org, e)
    await add_time_off(org, e, local_dt(0, 9), local_dt(0, 12))
    f_user, f = await make_technician(org, "f-inactive@sched.example.com")
    await give_skill(org, f, sched.skill_id)
    await set_weekly(org, f)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(TechnicianProfile).where(TechnicianProfile.id == f).values(is_active=False)
        )
        await db.commit()
    names.update(A=sched.tech_profile, B=sched.tech2_profile, C=c, D=d, E=e, F=f)
    # A is busy 10:30-11:30; B has a 2 h visit later the same day.
    busy = await triaged_request(sched)
    await assign(
        client,
        sched,
        busy,
        tech=sched.tech_profile,
        start=local_dt(0, 10, 30),
        end=local_dt(0, 11, 30),
    )
    loaded = await triaged_request(sched)
    await assign(
        client, sched, loaded, tech=sched.tech2_profile, start=local_dt(0, 14), end=local_dt(0, 16)
    )
    return names


async def test_candidates_flags_reasons_and_ordering(client, sched):
    ids = await _pool(client, sched)
    rid = await triaged_request(sched)
    data = await candidates(client, sched, rid, local_dt(0, 10), local_dt(0, 11))
    by_id = {c["technician_profile_id"]: c for c in data["items"]}

    assert ids["F"] not in by_id  # inactive technicians are not offered
    b = by_id[str(ids["B"])]
    assert (
        b["eligible"]
        and b["has_skills"]
        and b["is_available"]
        and not b["on_time_off"]
        and not b["has_conflict"]
    )
    assert b["load_minutes"] == 120 and b["reasons"] == []

    a = by_id[str(ids["A"])]
    assert not a["eligible"] and a["has_conflict"] and a["load_minutes"] == 60
    assert any("already has a visit" in r for r in a["reasons"])
    c = by_id[str(ids["C"])]
    assert (
        not c["has_skills"]
        and c["missing_skills"] == ["HVAC"]
        and "Missing required skills: HVAC" in c["reasons"]
    )
    d = by_id[str(ids["D"])]
    assert not d["is_available"] and any("availability" in r for r in d["reasons"])
    e = by_id[str(ids["E"])]
    assert e["on_time_off"] and any("time off" in r for r in e["reasons"])

    # Eligible first, then by lower load, then name.
    assert data["items"][0]["technician_profile_id"] == str(ids["B"])
    assert [i["eligible"] for i in data["items"]] == sorted(
        (i["eligible"] for i in data["items"]), reverse=True
    )
    assert data["total"] == 5  # A B C D E

    inactive = await candidates(
        client, sched, rid, local_dt(0, 10), local_dt(0, 11), "&include_inactive=true"
    )
    f = next(c for c in inactive["items"] if c["technician_profile_id"] == str(ids["F"]))
    assert not f["eligible"] and "Technician is deactivated" in f["reasons"]


async def test_candidate_filters_search_and_paging(client, sched):
    ids = await _pool(client, sched)
    rid = await triaged_request(sched)
    s, e = local_dt(0, 10), local_dt(0, 11)
    only = await candidates(client, sched, rid, s, e, "&eligible=true")
    assert [c["technician_profile_id"] for c in only["items"]] == [str(ids["B"])] and only[
        "total"
    ] == 1
    rest = await candidates(client, sched, rid, s, e, "&eligible=false")
    assert rest["total"] == 4 and str(ids["B"]) not in {
        c["technician_profile_id"] for c in rest["items"]
    }
    named = await candidates(client, sched, rid, s, e, "&q=timeoff")
    assert [c["technician_profile_id"] for c in named["items"]] == [str(ids["E"])]
    page = await candidates(client, sched, rid, s, e, "&page=2&page_size=2")
    assert len(page["items"]) == 2 and page["total"] == 5 and page["page"] == 2


async def test_the_requests_own_visit_is_not_a_conflict_when_looking_for_a_new_slot(client, sched):
    rid = await triaged_request(sched)
    await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 11))
    data = await candidates(client, sched, rid, local_dt(0, 10, 30), local_dt(0, 11, 30))
    a = next(c for c in data["items"] if c["technician_profile_id"] == str(sched.tech_profile))
    assert a["eligible"] and not a["has_conflict"]  # it can be rescheduled onto an overlapping slot
    other = await triaged_request(sched)
    data = await candidates(client, sched, other, local_dt(0, 10, 30), local_dt(0, 11, 30))
    a = next(c for c in data["items"] if c["technician_profile_id"] == str(sched.tech_profile))
    assert a["has_conflict"]  # but for any other request the slot is taken


async def test_candidate_endpoint_validates_window_roles_and_organization(client, sched):
    rid = await triaged_request(sched)
    s = local_dt(0, 10)
    base = f"/api/v1/requests/{rid}/candidates"
    h = sched.dispatcher.h(sched.org)
    assert (await client.get(f"{base}?{qs(s, s)}", headers=h)).json()["error"][
        "code"
    ] == "INVALID_TIME_WINDOW"
    assert (await client.get(f"{base}?{qs(s, s + timedelta(minutes=10))}", headers=h)).json()[
        "error"
    ]["code"] == "VISIT_TOO_SHORT"
    naive = "start_at=2031-01-05T10:00:00&end_at=2031-01-05T11:00:00"
    assert (await client.get(f"{base}?{naive}", headers=h)).json()["error"][
        "code"
    ] == "INVALID_TIME_WINDOW"
    assert (await client.get(base, headers=h)).status_code == 422
    for session in (sched.customer, sched.tech):
        assert (
            await client.get(
                f"{base}?{qs(s, s + timedelta(hours=1))}", headers=session.h(sched.org)
            )
        ).status_code == 403
    foreign = await build_sched(client, "Foreign")
    assert (
        await client.get(
            f"{base}?{qs(s, s + timedelta(hours=1))}", headers=foreign.dispatcher.h(foreign.org)
        )
    ).status_code == 404
    # Technicians of another organization never appear.
    data = await candidates(client, sched, rid, s, s + timedelta(hours=1))
    assert {c["technician_profile_id"] for c in data["items"]} == {
        str(sched.tech_profile),
        str(sched.tech2_profile),
    }


# ----------------------------------------------------------------------------- timeline -----
async def timeline(client, sched, qs_, session=None):
    r = await client.get(
        f"/api/v1/schedule?{qs_}", headers=(session or sched.dispatcher).h(sched.org)
    )
    assert r.status_code == 200, r.text
    return r.json()


def local_date(weekday):
    from tests.factories import BISHKEK

    return local_dt(weekday, 12).astimezone(BISHKEK).date()


async def test_day_timeline_shows_visits_statuses_minutes_and_utilization(client, sched):
    rid = await triaged_request(sched, title="Replace the compressor")
    await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 12))
    await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "ACCEPTED"},
        headers=sched.tech.h(sched.org),
    )

    data = await timeline(client, sched, f"from_date={local_date(0)}&days=1")
    assert data["timezone"] == "Asia/Bishkek"
    rows = {t["technician_profile_id"]: t for t in data["technicians"]}
    t = rows[str(sched.tech_profile)]
    assert (
        t["available_minutes"] == 540
        and t["assigned_minutes"] == 120
        and t["utilization_percent"] == 22.2
    )
    (visit,) = t["assignments"]
    assert visit["request_title"] == "Replace the compressor"
    assert (visit["status"], visit["request_status"]) == ("ACCEPTED", "ACCEPTED")
    assert visit["issues"] == [] and len(t["availability"]) == 1
    free = rows[str(sched.tech2_profile)]
    assert (
        free["assigned_minutes"] == 0
        and free["utilization_percent"] == 0.0
        and free["assignments"] == []
    )


async def test_week_timeline_covers_seven_days_and_clips_to_the_range(client, sched):
    r1, r2 = await triaged_request(sched), await triaged_request(sched)
    await assign(client, sched, r1, start=local_dt(0, 9), end=local_dt(0, 11))
    await assign(client, sched, r2, start=local_dt(4, 15), end=local_dt(4, 17))
    week = await timeline(client, sched, f"from_date={local_date(0)}&days=7")
    t = next(
        x for x in week["technicians"] if x["technician_profile_id"] == str(sched.tech_profile)
    )
    assert (
        t["available_minutes"] == 5 * 540
        and t["assigned_minutes"] == 240
        and len(t["assignments"]) == 2
    )
    assert len(t["availability"]) == 5
    # A one-day view of Friday only contains Friday's visit.
    friday = await timeline(client, sched, f"from_date={local_date(4)}&days=1")
    t = next(
        x for x in friday["technicians"] if x["technician_profile_id"] == str(sched.tech_profile)
    )
    assert [a["service_request_id"] for a in t["assignments"]] == [str(r2)] and t[
        "assigned_minutes"
    ] == 120
    # A weekend day has no availability, hence no utilization figure.
    saturday = await timeline(client, sched, f"from_date={local_date(5)}&days=1")
    assert all(
        x["available_minutes"] == 0 and x["utilization_percent"] is None
        for x in saturday["technicians"]
    )


async def test_declined_and_canceled_visits_do_not_appear_on_the_timeline(client, sched):
    rid = await triaged_request(sched)
    await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 11))
    await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "TRIAGED", "reason": "cannot come"},
        headers=sched.tech.h(sched.org),
    )
    data = await timeline(client, sched, f"from_date={local_date(0)}&days=1")
    assert all(t["assignments"] == [] for t in data["technicians"])


async def test_timeline_flags_visits_that_no_longer_fit_availability_or_time_off(client, sched):
    rid = await triaged_request(sched)
    await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 11))
    async with AsyncSessionLocal() as db:  # availability changed after the visit was booked
        await db.execute(
            delete(TechnicianAvailability).where(
                TechnicianAvailability.technician_profile_id == sched.tech_profile
            )
        )
        await db.commit()
    await set_weekly(sched.org, sched.tech_profile, days=[0], start=(12, 0), end=(18, 0))
    await add_time_off(sched.org, sched.tech_profile, local_dt(0, 10, 30), local_dt(0, 11, 30))
    data = await timeline(
        client,
        sched,
        f"from_date={local_date(0)}&days=1&technician_profile_id={sched.tech_profile}",
    )
    (t,) = data["technicians"]
    assert sorted(t["assignments"][0]["issues"]) == ["DURING_TIME_OFF", "OUTSIDE_AVAILABILITY"]
    assert len(t["time_off"]) == 1


async def test_a_visit_belongs_to_its_organization_local_day(client, sched):
    import uuid
    from datetime import UTC, datetime

    from app.models import Assignment
    from app.models.enums import AssignmentStatus, RequestStatus
    from tests.factories import make_request_in_state

    rid = await make_request_in_state(
        sched.org, sched.customer_id, RequestStatus.TRIAGED, category_id=sched.category_id
    )
    start = local_dt(1, 23, 0)  # Tuesday 23:00 local = 17:00 UTC
    async with AsyncSessionLocal() as db:
        db.add(
            Assignment(
                id=uuid.uuid4(),
                organization_id=sched.org,
                service_request_id=rid,
                technician_profile_id=sched.tech_profile,
                start_at=start,
                end_at=start + timedelta(minutes=30),
                timezone="Asia/Bishkek",
                status=AssignmentStatus.SCHEDULED,
            )
        )
        await db.commit()
    tue = await timeline(
        client,
        sched,
        f"from_date={local_date(1)}&days=1&technician_profile_id={sched.tech_profile}",
    )
    wed = await timeline(
        client,
        sched,
        f"from_date={local_date(2)}&days=1&technician_profile_id={sched.tech_profile}",
    )
    assert (
        len(tue["technicians"][0]["assignments"]) == 1
        and wed["technicians"][0]["assignments"] == []
    )
    assert (
        datetime.fromisoformat(tue["range_start"]).astimezone(UTC).hour == 18
    )  # 00:00 local = 18:00 UTC the day before


async def test_timeline_validation_roles_and_isolation(client, sched):
    h = sched.dispatcher.h(sched.org)
    assert (
        await client.get("/api/v1/schedule?from_date=2031-01-05&days=8", headers=h)
    ).status_code == 422
    assert (
        await client.get("/api/v1/schedule?from_date=2031-01-05&days=0", headers=h)
    ).status_code == 422
    assert (await client.get("/api/v1/schedule", headers=h)).status_code == 422
    for session in (sched.customer, sched.tech):
        assert (
            await client.get("/api/v1/schedule?from_date=2031-01-05", headers=session.h(sched.org))
        ).status_code == 403
    rid = await triaged_request(sched)
    await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 11))
    foreign = await build_sched(client, "Alien")
    data = await timeline(
        client, foreign, f"from_date={local_date(0)}&days=7", session=foreign.admin
    )
    assert all(t["assignments"] == [] for t in data["technicians"])
    assert not (
        {str(sched.tech_profile), str(sched.tech2_profile)}
        & {t["technician_profile_id"] for t in data["technicians"]}
    )

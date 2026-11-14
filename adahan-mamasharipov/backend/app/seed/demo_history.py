"""DEMO-ONLY history: about thirty requests over the last month so reports, schedules and the
technician app are not empty on a fresh clone.

The requests go through the real HTTP API (in process, no network), so status history, SLA
clocks, notifications, stock and estimates are produced by the same code as in production. After
that the timestamps of the finished work are moved into the past with plain SQL.

Runs once: when the demo organization already has requests, nothing is created (safe to re-run).
All dates are relative to "today" in the organization time zone.
"""

import logging
import struct
import uuid
import zlib
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, select, text

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Organization, ServiceRequest
from app.seed.seed_data import DEMO_PASSWORD, ORG_A

# (title, category, priority)
JOBS = [
    ("Boiler pump noise in plant room", "HVAC repair", "HIGH"),
    ("Replace burnt-out corridor lamps", "Electrical", "LOW"),
    ("Rooftop chiller not cooling", "HVAC repair", "HIGH"),
    ("Socket sparks in meeting room 2", "Electrical", "HIGH"),
    ("Server room temperature alarm", "HVAC repair", "HIGH"),
    ("Wi-Fi access point offline on 4th floor", "IT & network", "NORMAL"),
    ("Thermostat reset in lobby", "HVAC repair", "LOW"),
    ("Distribution board labelling", "Electrical", "LOW"),
    ("Ventilation fan vibrating loudly", "HVAC repair", "NORMAL"),
    ("Emergency exit light battery check", "Electrical", "NORMAL"),
    ("Printer network setup for accounting", "IT & network", "LOW"),
    ("Water leak under AC unit in office 210", "HVAC repair", "NORMAL"),
    ("Power outage on east wing outlets", "Electrical", "HIGH"),
    ("Badge reader not responding at entrance", "IT & network", "NORMAL"),
    ("Filter replacement for air handling unit", "HVAC repair", "LOW"),
    ("Circuit breaker trips every afternoon", "Electrical", "HIGH"),
    ("Meeting room display has no signal", "IT & network", "NORMAL"),
    ("Heat pump error code E4", "HVAC repair", "NORMAL"),
    ("Replace faulty light switches on floor 2", "Electrical", "LOW"),
    ("Intercom crackling at the main gate", "IT & network", "LOW"),
]
OPEN_NEW = [  # waiting for triage
    ("Heating radiator cold in office 115", "HVAC repair", "HIGH"),
    ("Flickering lights in the main hallway", "Electrical", "NORMAL"),
    ("Network cabinet cleanup requested", "IT & network", "LOW"),
    ("Air conditioner leaking water on 3rd floor", "HVAC repair", "NORMAL"),
]
OPEN_STUCK = [  # triaged but never scheduled: shows up as overdue
    ("Cooling tower fan belt replacement", "HVAC repair", "HIGH"),
    ("Emergency lighting test failure", "Electrical", "HIGH"),
]
UPCOMING = [  # scheduled visits for the next days
    ("Boiler pressure dropping in basement", "HVAC repair", "HIGH", "tech@apex.example.com"),
    ("Flickering emergency lights in stairwell", "Electrical", "NORMAL", "tech2@apex.example.com"),
    ("Office router replacement", "IT & network", "NORMAL", "tech2@apex.example.com"),
    ("Annual AC inspection, floors 1-3", "HVAC repair", "LOW", "tech@apex.example.com"),
]
DESCRIPTION = (
    "Reported by the tenant: the problem has been present for a few days and affects daily "
    "work on site."
)
TECH_PROFILE = {
    "tech@apex.example.com": uuid.uuid5(
        uuid.UUID("5f1e0d0c-0000-4000-8000-00000000f1f1"), "tech-profile:tech@apex.example.com"
    ),
    "tech2@apex.example.com": uuid.uuid5(
        uuid.UUID("5f1e0d0c-0000-4000-8000-00000000f1f1"), "tech-profile:tech2@apex.example.com"
    ),
}


def _png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return (
            struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    pixels = b"".join(b"\x00" + bytes([200, 120, 40]) * 16 for _ in range(16))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


class Api:
    """Tiny in-process client for the application's own HTTP API."""

    def __init__(self, client: httpx.AsyncClient, org_id: str) -> None:
        self.client = client
        self.org_id = org_id
        self.tokens: dict[str, str] = {}

    async def login(self, email: str) -> None:
        resp = await self.client.post(
            "/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD}
        )
        resp.raise_for_status()
        self.tokens[email] = resp.json()["access_token"]

    async def call(self, who: str, method: str, path: str, ok=(200, 201), **kwargs):
        headers = {
            "Authorization": f"Bearer {self.tokens[who]}",
            "X-Organization-Id": self.org_id,
            **kwargs.pop("headers", {}),
        }
        resp = await self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)
        if resp.status_code not in ok:
            raise RuntimeError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}")
        return resp.json() if resp.content else None


def _weekdays_back(start: date):
    day = start
    while True:
        if day.weekday() < 5:
            yield day
        day -= timedelta(days=1)


async def _shift(db, request_id: str, delta: timedelta, early_extra: timedelta) -> None:
    """Move every timestamp of one request by ``delta``; the intake steps by ``early_extra`` more."""
    params = {"rid": request_id, "d": delta, "e": early_extra}
    stmts = [
        "update service_requests set created_at=created_at+@D-@E, updated_at=updated_at+@D,"
        " sla_at_risk_at=sla_at_risk_at+@D-@E, sla_due_at=sla_due_at+@D-@E,"
        " escalated_at=escalated_at+@D, sla_paused_at=sla_paused_at+@D where id=:rid",
        "update request_status_history set created_at=created_at+@D-"
        "(case when to_status in ('SUBMITTED','TRIAGED','SCHEDULED') then @E else interval '0' end),"
        " updated_at=updated_at+@D where service_request_id=:rid",
        "update evidence_files set created_at=created_at+@D, updated_at=updated_at+@D"
        " where service_request_id=:rid",
        "update work_notes set created_at=created_at+@D, updated_at=updated_at+@D"
        " where service_request_id=:rid",
        "update material_usages set used_at=used_at+@D, created_at=created_at+@D,"
        " updated_at=updated_at+@D where service_request_id=:rid",
        "update sla_events set occurred_at=occurred_at+@D, due_at=due_at+@D,"
        " created_at=created_at+@D, updated_at=updated_at+@D where service_request_id=:rid",
        "update estimates set created_at=created_at+@D, submitted_at=submitted_at+@D,"
        " decided_at=decided_at+@D, updated_at=updated_at+@D where service_request_id=:rid",
        "update feedback set created_at=created_at+@D, updated_at=updated_at+@D"
        " where service_request_id=:rid",
        "update notifications set created_at=created_at+@D, updated_at=updated_at+@D,"
        " read_at=coalesce(read_at+@D, created_at+@D) where service_request_id=:rid",
    ]
    for sql in stmts:
        sql = sql.replace("@D", "CAST(:d AS interval)").replace("@E", "CAST(:e AS interval)")
        await db.execute(text(sql), params)


async def seed_demo_history() -> str:
    for noisy in ("httpx", "fixflow.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    async with AsyncSessionLocal() as db:
        existing = (
            await db.execute(
                select(func.count())
                .select_from(ServiceRequest)
                .where(ServiceRequest.organization_id == ORG_A)
            )
        ).scalar_one()
        if existing:
            return f"skipped ({existing} requests already exist)"
        tz = ZoneInfo(
            (
                await db.execute(select(Organization.timezone).where(Organization.id == ORG_A))
            ).scalar_one()
        )

    now_local = datetime.now(tz)
    today = now_local.date()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://seed") as client:
        api = Api(client, str(ORG_A))
        for email in (
            "customer@apex.example.com",
            "dispatcher@apex.example.com",
            "admin@apex.example.com",
            "tech@apex.example.com",
            "tech2@apex.example.com",
        ):
            await api.login(email)
        cust, disp = "customer@apex.example.com", "dispatcher@apex.example.com"
        categories = {
            c["name"]: c["id"] for c in (await api.call(cust, "GET", "/categories"))["items"]
        }
        prop = (await api.call(cust, "GET", "/properties"))["items"][0]["id"]
        items = (await api.call("tech@apex.example.com", "GET", "/inventory"))["items"]
        stock = {i["code"]: i["id"] for i in items}
        material_codes = {
            "HVAC repair": ["FLT-001", "PIP-015"],
            "Electrical": ["CBL-25", "BRK-16", "LMP-LED"],
            "IT & network": ["NET-CAT6", "CBL-25"],
        }

        async def create(title, category, priority) -> str:
            made = await api.call(
                cust,
                "POST",
                "/requests",
                json={
                    "title": title,
                    "description": DESCRIPTION,
                    "category_id": categories[category],
                    "property_id": prop,
                    "priority": priority,
                },
            )
            return made["id"]

        async def triage_and_assign(rid, email, start: datetime) -> None:
            await api.call(
                disp, "POST", f"/requests/{rid}/transitions", json={"to_status": "TRIAGED"}
            )
            await api.call(
                disp,
                "POST",
                "/assignments",
                json={
                    "service_request_id": rid,
                    "technician_profile_id": str(TECH_PROFILE[email]),
                    "start_at": start.astimezone(ZoneInfo("UTC")).isoformat(),
                    "end_at": (start + timedelta(hours=2)).astimezone(ZoneInfo("UTC")).isoformat(),
                },
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )

        async def estimate(rid) -> None:
            est = await api.call(
                disp,
                "POST",
                f"/requests/{rid}/estimates",
                json={
                    "labor_minutes": 120,
                    "labor_rate_per_hour_tyiyn": 150000,
                    "lines": [
                        {
                            "description": "Parts and consumables",
                            "quantity": 1,
                            "unit_price_tyiyn": 90000,
                        }
                    ],
                },
            )
            await api.call(disp, "POST", f"/estimates/{est['id']}/submit")
            await api.call(
                cust, "POST", f"/estimates/{est['id']}/decision", json={"decision": "APPROVE"}
            )

        async def do_work(rid, email, category, i, close: bool) -> None:
            for to in ("ACCEPTED", "IN_PROGRESS"):
                await api.call(
                    email, "POST", f"/requests/{rid}/transitions", json={"to_status": to}
                )
            await api.call(
                email,
                "POST",
                f"/requests/{rid}/notes",
                json={
                    "client_command_id": str(uuid.uuid4()),
                    "visibility": "PUBLIC",
                    "body": "Arrived on site, inspected the equipment and started the repair.",
                },
            )
            code = material_codes[category][i % len(material_codes[category])]
            await api.call(
                email,
                "POST",
                f"/requests/{rid}/materials",
                json={
                    "client_command_id": str(uuid.uuid4()),
                    "inventory_item_id": stock[code],
                    "quantity": 1 + i % 3,
                },
            )
            boundary = "----seed" + uuid.uuid4().hex
            fields = {"kind": "COMPLETION_PHOTO", "client_command_id": str(uuid.uuid4())}
            body = b"".join(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                for k, v in fields.items()
            )
            body += (
                (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="done.png"\r\n'
                    "Content-Type: image/png\r\n\r\n"
                ).encode()
                + _png()
                + f"\r\n--{boundary}--\r\n".encode()
            )
            await api.call(
                email,
                "POST",
                f"/requests/{rid}/files",
                content=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            )
            await api.call(
                email,
                "POST",
                f"/requests/{rid}/transitions",
                json={
                    "to_status": "COMPLETED",
                    "summary": "Fault found and repaired, equipment tested and working normally.",
                    "materials_confirmed": True,
                },
            )
            if close:
                await api.call(
                    disp,
                    "POST",
                    f"/requests/{rid}/transitions",
                    json={
                        "to_status": "CLOSED",
                        "reason": "Work verified and accepted by the customer",
                    },
                )
                if i % 2 == 0:
                    await api.call(
                        cust,
                        "POST",
                        f"/requests/{rid}/feedback",
                        json={"rating": 3 + i % 3, "comment": "Quick and tidy work."},
                    )

        moves: list[tuple[str, str, date, int]] = []  # request, technician, day, hour slot
        # 1. Finished work: one job per working day, going back from yesterday.
        days = _weekdays_back(today - timedelta(days=1))
        future_day = today + timedelta(days=60)  # a free slot to book before moving into the past
        while future_day.weekday() >= 5:
            future_day += timedelta(days=1)
        for i, (title, category, priority) in enumerate(JOBS):
            email = (
                "tech2@apex.example.com"
                if category == "IT & network" or i % 5 == 4
                else "tech@apex.example.com"
            )
            day = next(days)
            hour = (9, 12, 15)[i % 3]
            rid = await create(title, category, priority)
            slot = datetime.combine(future_day, time(hour), tzinfo=tz)
            await triage_and_assign(rid, email, slot)
            if i % 4 == 1:
                await estimate(rid)
            await do_work(rid, email, category, i, close=i % 4 != 3)
            moves.append((rid, email, day, hour))

        # 2. Still open: waiting for triage, and triaged-but-unscheduled (overdue).
        stale: list[tuple[str, timedelta]] = []
        for k, (title, category, priority) in enumerate(OPEN_NEW):
            stale.append((await create(title, category, priority), timedelta(days=k, hours=k * 3)))
        for k, (title, category, priority) in enumerate(OPEN_STUCK):
            rid = await create(title, category, priority)
            await api.call(
                disp, "POST", f"/requests/{rid}/transitions", json={"to_status": "TRIAGED"}
            )
            stale.append((rid, timedelta(days=6 + 3 * k)))

        # 3. Upcoming visits (today if there is time left, then the next days).
        first = today if now_local.hour <= 14 else today + timedelta(days=1)
        slots: dict[str, int] = {}
        for k, (title, category, priority, email) in enumerate(UPCOMING):
            day = first + timedelta(days=k // 2 if k else 0)
            n = slots.get(f"{email}:{day}", 0)
            slots[f"{email}:{day}"] = n + 1
            hour = max(10 + 3 * n, now_local.hour + 2) if day == today else 10 + 3 * n
            rid = await create(title, category, priority)
            await triage_and_assign(rid, email, datetime.combine(day, time(hour), tzinfo=tz))

    # 4. Move finished work and old open requests into the past.
    async with AsyncSessionLocal() as db:
        for rid, _email, day, hour in moves:
            done_at = (
                await db.execute(
                    text(
                        "select max(created_at) from request_status_history"
                        " where service_request_id=:rid and to_status='COMPLETED'"
                    ),
                    {"rid": rid},
                )
            ).scalar_one()
            target = datetime.combine(day, time(hour + 3), tzinfo=tz)
            await _shift(db, rid, target - done_at, timedelta(days=2))
            start = datetime.combine(day, time(hour), tzinfo=tz)
            await db.execute(
                text("update assignments set start_at=:s, end_at=:e where service_request_id=:rid"),
                {"rid": rid, "s": start, "e": start + timedelta(hours=2)},
            )
        for rid, age in stale:
            await _shift(db, rid, -age, timedelta(0))
        await db.commit()
    return (
        f"{len(moves)} finished, {len(OPEN_NEW)} new, {len(OPEN_STUCK)} overdue, "
        f"{len(UPCOMING)} upcoming requests"
    )

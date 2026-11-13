"""Notes (COMM-01/02, API-04, MOB-06/07), note attachments and metadata stripping (COMM-05)."""

import asyncio
import io
import uuid

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import WorkNote
from app.models.enums import RequestStatus
from tests.factories import build_world, make_request_in_state, png_bytes

S = RequestStatus


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


async def _task(world, status=S.IN_PROGRESS):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=world.tech_profile
    )


async def _note(client, session, org, rid, body="Replaced the valve seal", vis="PUBLIC", cmd=None):
    return await client.post(
        f"/api/v1/requests/{rid}/notes",
        json={"client_command_id": str(cmd or uuid.uuid4()), "visibility": vis, "body": body},
        headers=session.h(org),
    )


async def _count_notes() -> int:
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(WorkNote))).scalar_one()


async def test_internal_notes_are_hidden_from_the_customer(client, world):
    rid = await _task(world)
    assert (
        await _note(client, world.dispatcher, world.org, rid, "Staff only", "INTERNAL")
    ).status_code == 201
    assert (
        await _note(client, world.tech, world.org, rid, "Parts ordered", "INTERNAL")
    ).status_code == 201
    assert (
        await _note(client, world.tech, world.org, rid, "Arriving at 10", "PUBLIC")
    ).status_code == 201

    for path in (f"/api/v1/requests/{rid}/notes", f"/api/v1/requests/{rid}"):
        body = (await client.get(path, headers=world.customer.h(world.org))).json()
        notes = body if isinstance(body, list) else body["notes"]
        assert [n["body"] for n in notes] == ["Arriving at 10"]
    staff = await client.get(f"/api/v1/requests/{rid}/notes", headers=world.dispatcher.h(world.org))
    assert len(staff.json()) == 3


async def test_who_may_write_which_note(client, world):
    rid = await _task(world)
    internal = await _note(client, world.customer, world.org, rid, "Secret", "INTERNAL")
    assert internal.status_code == 403
    assert internal.json()["error"]["code"] == "INTERNAL_NOTE_FORBIDDEN"
    assert (await _note(client, world.customer, world.org, rid, "Thanks!")).status_code == 201
    # Another customer and an unassigned technician cannot see the request at all.
    assert (await _note(client, world.customer2, world.org, rid)).status_code == 404
    assert (await _note(client, world.tech2, world.org, rid)).status_code == 404
    blank = await _note(client, world.tech, world.org, rid, "   ")
    assert blank.status_code == 422


async def test_closed_request_rejects_new_notes(client, world):
    for status in (S.CLOSED, S.CANCELED):
        rid = await _task(world, status)
        r = await _note(client, world.dispatcher, world.org, rid)
        assert r.status_code == 409 and r.json()["error"]["code"] == "REQUEST_CLOSED"


async def test_repeated_note_command_creates_one_note(client, world):
    rid = await _task(world)
    cmd = uuid.uuid4()
    first = await _note(client, world.tech, world.org, rid, cmd=cmd)
    again = await _note(client, world.tech, world.org, rid, cmd=cmd)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert await _count_notes() == 1

    changed = await _note(client, world.tech, world.org, rid, body="Something else", cmd=cmd)
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    other_user = await _note(client, world.dispatcher, world.org, rid, cmd=cmd)
    assert other_user.status_code == 409
    assert await _count_notes() == 1


async def test_concurrent_deliveries_of_one_note_create_exactly_one(client, world):
    rid = await _task(world)
    cmd = uuid.uuid4()
    results = await asyncio.gather(
        *[_note(client, world.tech, world.org, rid, cmd=cmd) for _ in range(6)]
    )
    assert sorted(r.status_code for r in results) == [200] * 5 + [201]
    assert len({r.json()["id"] for r in results}) == 1
    assert await _count_notes() == 1


async def test_note_after_reassignment_is_refused_and_not_published(client, world):
    """E2E-05: the server never accepts a stale note from a technician who lost the task."""
    rid = await _task(world, S.SCHEDULED)
    unassign = await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "TRIAGED", "reason": "Customer asked for another day"},
        headers=world.dispatcher.h(world.org),
    )
    assert unassign.status_code == 200
    r = await _note(client, world.tech, world.org, rid, "Written while offline")
    assert r.status_code == 404
    assert await _count_notes() == 0


async def test_notes_of_other_organizations_are_unreachable(client, world):
    other = await build_world(client, "Remote")
    rid = await _task(world)
    await _note(client, world.dispatcher, world.org, rid, "Ours")
    r = await client.get(f"/api/v1/requests/{rid}/notes", headers=other.dispatcher.h(other.org))
    assert r.status_code == 404
    assert (await _note(client, other.dispatcher, other.org, rid)).status_code == 404


async def _attach(client, session, org, rid, note_id, data=None, cmd=None):
    form = {"kind": "NOTE_ATTACHMENT", "note_id": note_id}
    if cmd:
        form["client_command_id"] = cmd
    return await client.post(
        f"/api/v1/requests/{rid}/files",
        data=form,
        files={"file": ("p.png", data or png_bytes(), "image/png")},
        headers=session.h(org),
    )


async def test_attachments_of_internal_notes_are_hidden_from_customers(client, world):
    rid = await _task(world)
    internal = (await _note(client, world.tech, world.org, rid, "Damage photo", "INTERNAL")).json()
    public = (await _note(client, world.tech, world.org, rid, "Done photo", "PUBLIC")).json()
    hidden = await _attach(client, world.tech, world.org, rid, internal["id"])
    shown = await _attach(client, world.tech, world.org, rid, public["id"])
    assert hidden.status_code == shown.status_code == 201
    assert hidden.json()["note_id"] == internal["id"]

    listed = await client.get(f"/api/v1/requests/{rid}/files", headers=world.customer.h(world.org))
    ids = {f["id"] for f in listed.json()}
    assert shown.json()["id"] in ids and hidden.json()["id"] not in ids
    blocked = await client.get(
        f"/api/v1/files/{hidden.json()['id']}", headers=world.customer.h(world.org)
    )
    assert blocked.status_code == 404
    assert (
        await client.get(
            f"/api/v1/files/{hidden.json()['id']}", headers=world.dispatcher.h(world.org)
        )
    ).status_code == 200


async def test_only_the_author_attaches_to_a_note(client, world):
    rid = await _task(world)
    note = (await _note(client, world.dispatcher, world.org, rid, "Staff note")).json()
    r = await _attach(client, world.tech, world.org, rid, note["id"])
    assert r.status_code == 403 and r.json()["error"]["code"] == "NOT_NOTE_AUTHOR"
    missing = await _attach(client, world.dispatcher, world.org, rid, str(uuid.uuid4()))
    assert missing.status_code == 404


async def test_uploaded_images_are_reencoded_without_exif(client, world):
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    exif[0x0131] = "GPS-leaking-software"  # Software
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (10, 120, 200)).save(buf, format="JPEG", exif=exif.tobytes())
    original = buf.getvalue()
    with Image.open(io.BytesIO(original)) as probe:
        assert dict(probe.getexif())  # the upload really carries metadata

    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    r = await client.post(
        f"/api/v1/requests/{rid}/files",
        data={"kind": "REQUEST_IMAGE"},
        files={"file": ("x.jpg", original, "image/jpeg")},
        headers=world.customer.h(world.org),
    )
    assert r.status_code == 201, r.text
    served = await client.get(
        f"/api/v1/files/{r.json()['id']}", headers=world.customer.h(world.org)
    )
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
    assert b"SecretCam" not in served.content
    with Image.open(io.BytesIO(served.content)) as image:
        assert image.size == (40, 30)
        assert not dict(image.getexif())

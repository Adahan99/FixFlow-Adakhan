"""Image uploads and protected downloads (COMM-05, COMM-06, SEC-04, REQ-01)."""

import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import AuditEvent, EvidenceFile
from app.models.enums import RequestStatus
from tests.factories import (
    build_world,
    make_request_in_state,
    png_bytes,
)

S = RequestStatus


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


def stored_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file()]


async def upload(
    client,
    session,
    org,
    rid,
    data,
    name="photo.png",
    ctype="image/png",
    kind="REQUEST_IMAGE",
    **form,
):
    return await client.post(
        f"/api/v1/requests/{rid}/files",
        data={"kind": kind, **form},
        files={"file": (name, data, ctype)},
        headers=session.h(org),
    )


async def test_customer_uploads_images_and_downloads_them_back(client, world, upload_dir):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    png = png_bytes(30, 20)
    r = await upload(client, world.customer, world.org, rid, png)
    assert r.status_code == 201
    meta = r.json()
    assert (meta["content_type"], meta["width"], meta["height"], meta["size_bytes"]) == (
        "image/png",
        30,
        20,
        len(png),
    )

    files = stored_files(upload_dir)
    assert len(files) == 1 and files[0].parent.name == str(world.org) and files[0].suffix == ".png"

    dl = await client.get(f"/api/v1/files/{meta['id']}", headers=world.customer.h(world.org))
    assert dl.status_code == 200 and dl.content == png
    assert (
        dl.headers["content-type"] == "image/png"
        and dl.headers["x-content-type-options"] == "nosniff"
    )
    # Staff of the same organization may view it too; it also shows up in the request details.
    assert (
        await client.get(f"/api/v1/files/{meta['id']}", headers=world.dispatcher.h(world.org))
    ).status_code == 200
    detail = (
        await client.get(f"/api/v1/requests/{rid}", headers=world.customer.h(world.org))
    ).json()
    assert [f["id"] for f in detail["files"]] == [meta["id"]]
    async with AsyncSessionLocal() as db:
        assert (
            await db.execute(select(AuditEvent.action).where(AuditEvent.action == "FILE_UPLOADED"))
        ).scalar_one()


async def test_jpeg_png_webp_are_accepted_and_other_types_refused(client, world):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    for fmt, expected in (("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
        r = await upload(
            client,
            world.customer,
            world.org,
            rid,
            png_bytes(fmt=fmt),
            ctype="application/octet-stream",
        )
        assert (
            r.status_code == 201 and r.json()["content_type"] == expected
        )  # detected, not declared
    rid2 = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    gif = png_bytes(fmt="GIF")
    r = await upload(client, world.customer, world.org, rid2, gif, name="a.gif", ctype="image/gif")
    assert r.status_code == 400 and r.json()["error"]["code"] == "UNSUPPORTED_IMAGE_TYPE"
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    r = await upload(client, world.customer, world.org, rid2, svg, name="a.png", ctype="image/png")
    assert r.json()["error"]["code"] == "INVALID_IMAGE"  # a lying content type does not help
    r = await upload(client, world.customer, world.org, rid2, b"RIFF" + b"x" * 100)
    assert r.json()["error"]["code"] == "INVALID_IMAGE"  # magic bytes alone are not enough
    r = await upload(client, world.customer, world.org, rid2, png_bytes()[:40])  # truncated PNG
    assert r.json()["error"]["code"] == "INVALID_IMAGE"
    r = await upload(client, world.customer, world.org, rid2, b"")
    assert r.json()["error"]["code"] == "EMPTY_FILE"


async def test_size_and_dimension_limits(client, world, monkeypatch, upload_dir):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 1024)
    big = png_bytes(400, 400)
    assert len(big) > 0
    r = await upload(client, world.customer, world.org, rid, big + b"0" * 2000)
    assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 10 * 1024 * 1024)
    r = await upload(client, world.customer, world.org, rid, png_bytes(8001, 1))
    assert r.status_code == 400 and r.json()["error"]["code"] == "IMAGE_TOO_LARGE"
    assert stored_files(upload_dir) == []  # nothing left behind by refused uploads
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(EvidenceFile.id))).all() == []


async def test_at_most_three_request_images_even_when_uploaded_concurrently(
    client, world, upload_dir
):
    import asyncio

    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    results = await asyncio.gather(
        *[upload(client, world.customer, world.org, rid, png_bytes(10 + i, 10)) for i in range(6)]
    )
    assert sorted(r.status_code for r in results) == [201, 201, 201, 409, 409, 409]
    assert all(
        r.json()["error"]["code"] == "TOO_MANY_IMAGES" for r in results if r.status_code == 409
    )
    async with AsyncSessionLocal() as db:
        assert len((await db.execute(select(EvidenceFile.id))).all()) == 3
    assert len(stored_files(upload_dir)) == 3


async def test_client_file_names_cannot_influence_the_storage_path(client, world, upload_dir):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    r = await upload(
        client, world.customer, world.org, rid, png_bytes(), name="../../../etc/evil.png"
    )
    assert r.status_code == 201
    (stored,) = stored_files(upload_dir)
    assert "evil" not in stored.name and upload_dir.resolve() in stored.resolve().parents
    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(EvidenceFile))).scalar_one()
    assert row.original_name == "image" and ".." not in row.storage_key
    assert not (upload_dir.parent / "etc").exists()


async def test_a_failure_after_the_bytes_are_written_leaves_no_file_and_no_row(
    client, world, monkeypatch, upload_dir
):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)

    async def boom(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr("app.services.files._insert_row", boom)
    r = await upload(client, world.customer, world.org, rid, png_bytes())
    assert r.status_code == 500
    assert stored_files(upload_dir) == []  # SEC-04: no orphan, nothing reachable
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(EvidenceFile.id))).all() == []


async def test_download_is_authorized_per_request_and_per_organization(client, world):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    fid = (await upload(client, world.customer, world.org, rid, png_bytes())).json()["id"]
    url = f"/api/v1/files/{fid}"

    assert (await client.get(url)).status_code == 401  # no anonymous access
    assert (
        await client.get(url, headers=world.customer2.h(world.org))
    ).status_code == 404  # other customer
    assert (
        await client.get(url, headers=world.tech.h(world.org))
    ).status_code == 404  # not assigned
    rival = await build_world(client, "Rival")
    assert (
        await client.get(url, headers=rival.admin.h(rival.org))
    ).status_code == 404  # other organization
    assert (
        await client.get(url, headers=rival.admin.h(world.org))
    ).status_code == 403  # not even a member
    assert (
        await client.get(f"/api/v1/files/{uuid.uuid4()}", headers=world.customer.h(world.org))
    ).status_code == 404

    # An assigned technician may view it.
    task = await make_request_in_state(
        world.org, world.customer_id, S.ACCEPTED, technician_profile_id=world.tech_profile
    )
    tid = (await upload(client, world.customer, world.org, task, png_bytes())).json()["id"]
    assert (
        await client.get(f"/api/v1/files/{tid}", headers=world.tech.h(world.org))
    ).status_code == 200


async def test_file_survives_a_restart_of_the_api(client, world, upload_dir):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    fid = (await upload(client, world.customer, world.org, rid, png_bytes())).json()["id"]
    # The bytes live in the volume and the metadata in PostgreSQL, not in process memory.
    (stored,) = stored_files(upload_dir)
    assert stored.stat().st_size > 0
    assert (
        await client.get(f"/api/v1/files/{fid}", headers=world.customer.h(world.org))
    ).status_code == 200
    os.replace(stored, stored.with_suffix(".moved"))
    assert (
        await client.get(f"/api/v1/files/{fid}", headers=world.customer.h(world.org))
    ).status_code == 404


async def test_who_may_upload_which_kind(client, world):
    submitted = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    # Request images: only the author.
    for session in (world.customer2, world.dispatcher, world.admin, world.tech):
        r = await upload(client, session, world.org, submitted, png_bytes())
        assert r.status_code in (403, 404)
    # Completion photos: only the assigned technician and only while working.
    in_progress = await make_request_in_state(
        world.org,
        world.customer_id,
        S.IN_PROGRESS,
        technician_profile_id=world.tech_profile,
        photo=False,
    )
    assert (
        await upload(
            client, world.customer, world.org, in_progress, png_bytes(), kind="COMPLETION_PHOTO"
        )
    ).status_code == 403
    assert (
        await upload(
            client, world.dispatcher, world.org, in_progress, png_bytes(), kind="COMPLETION_PHOTO"
        )
    ).status_code == 403
    assert (
        await upload(
            client, world.tech2, world.org, in_progress, png_bytes(), kind="COMPLETION_PHOTO"
        )
    ).status_code == 404
    assert (
        await upload(
            client, world.tech, world.org, in_progress, png_bytes(), kind="COMPLETION_PHOTO"
        )
    ).status_code == 201
    accepted = await make_request_in_state(
        world.org, world.customer_id, S.ACCEPTED, technician_profile_id=world.tech_profile
    )
    r = await upload(client, world.tech, world.org, accepted, png_bytes(), kind="COMPLETION_PHOTO")
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_REQUEST_STATE"
    r = await upload(
        client, world.customer, world.org, submitted, png_bytes(), kind="NOTE_ATTACHMENT"
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "NOTE_REQUIRED"


async def test_repeated_client_command_creates_only_one_file(client, world, upload_dir):
    task = await make_request_in_state(
        world.org,
        world.customer_id,
        S.IN_PROGRESS,
        technician_profile_id=world.tech_profile,
        photo=False,
    )
    cmd = str(uuid.uuid4())
    png = png_bytes(14, 14)
    first = await upload(
        client, world.tech, world.org, task, png, kind="COMPLETION_PHOTO", client_command_id=cmd
    )
    again = await upload(
        client, world.tech, world.org, task, png, kind="COMPLETION_PHOTO", client_command_id=cmd
    )
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert len(stored_files(upload_dir)) == 1
    different = await upload(
        client,
        world.tech,
        world.org,
        task,
        png_bytes(15, 15),
        kind="COMPLETION_PHOTO",
        client_command_id=cmd,
    )
    assert (
        different.status_code == 409
        and different.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    )
    async with AsyncSessionLocal() as db:
        assert len((await db.execute(select(EvidenceFile.id))).all()) == 1

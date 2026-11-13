"""Evidence image storage (COMM-05, COMM-06, SEC-04).

* the declared content type and the client file name are never trusted: the bytes are decoded
  with Pillow (verify + full load), the pixel count and side length are limited, and the image
  is re-encoded so EXIF/metadata (e.g. GPS position) are not stored or served;
* bytes are written to a temporary name and atomically renamed, the DB row is inserted only
  afterwards, and the file is removed if anything fails -> no orphan files, no half-records;
* storage keys are generated server-side (``<org>/<uuid>.<ext>``): path traversal is impossible.
"""

import asyncio
import hashlib
import io
import logging
import os
import uuid
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext
from app.core.config import settings
from app.core.exceptions import BusinessRuleError, ConflictError, FixFlowAPIException
from app.models import EvidenceFile, ServiceRequest
from app.models.enums import FileKind, RequestStatus
from app.services.audit import record_audit

logger = logging.getLogger("fixflow.files")

MAX_REQUEST_IMAGES = 3  # REQ-01
MAX_IMAGE_SIDE_PX = 8000
MAX_IMAGE_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS  # decompression-bomb guard
_FORMATS = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}
_CHUNK = 64 * 1024


def storage_root() -> Path:
    return Path(settings.UPLOAD_DIR).resolve()


def path_for(storage_key: str) -> Path:
    root = storage_root()
    path = (root / storage_key).resolve()
    if root not in path.parents:  # defense in depth; keys are server generated
        raise BusinessRuleError("Invalid storage key", "INVALID_STORAGE_KEY")
    return path


async def _read_limited(upload: UploadFile) -> bytes:
    limit = settings.MAX_UPLOAD_SIZE_BYTES
    buffer = bytearray()
    while chunk := await upload.read(_CHUNK):
        buffer.extend(chunk)
        if len(buffer) > limit:
            raise FixFlowAPIException(
                413, "PAYLOAD_TOO_LARGE", f"Image exceeds the {limit // (1024 * 1024)} MiB limit"
            )
    if not buffer:
        raise BusinessRuleError("The uploaded file is empty", "EMPTY_FILE")
    return bytes(buffer)


def _sanitize(data: bytes) -> tuple[bytes, str, str, int, int]:
    """Validates and re-encodes; returns (bytes, content_type, extension, width, height)."""
    content_type, ext, _, _ = _inspect(data)
    with Image.open(io.BytesIO(data)) as source:
        source.load()
        fmt = source.format
        image = ImageOps.exif_transpose(source)  # keep the visible orientation, drop the tag
        if fmt == "JPEG" and image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        out = io.BytesIO()
        # No exif/pnginfo/icc arguments are passed, so metadata is not written.
        if fmt == "JPEG":
            image.save(out, format="JPEG", quality=90)
        elif fmt == "PNG":
            image.save(out, format="PNG")
        else:
            image.save(out, format="WEBP", quality=90)
        width, height = image.size
    clean = out.getvalue()
    if len(clean) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise FixFlowAPIException(413, "PAYLOAD_TOO_LARGE", "Image is too large after processing")
    return clean, content_type, ext, width, height


def _inspect(data: bytes) -> tuple[str, str, int, int]:
    """Returns (content_type, extension, width, height) or raises INVALID_IMAGE."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt, (width, height) = probe.format, probe.size
            probe.verify()
        with Image.open(io.BytesIO(data)) as full:  # a full decode catches truncated payloads
            full.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise BusinessRuleError("The file is not a valid image", "INVALID_IMAGE") from None
    if fmt not in _FORMATS:
        raise BusinessRuleError(
            "Only JPEG, PNG and WebP images are accepted", "UNSUPPORTED_IMAGE_TYPE"
        )
    if width > MAX_IMAGE_SIDE_PX or height > MAX_IMAGE_SIDE_PX:
        raise BusinessRuleError(
            f"Image dimensions must not exceed {MAX_IMAGE_SIDE_PX}px", "IMAGE_TOO_LARGE"
        )
    content_type, ext = _FORMATS[fmt]
    return content_type, ext, width, height


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:  # pragma: no cover - best effort cleanup
        logger.warning("could not remove file", extra={"path": str(path)})


async def store_image(
    db: AsyncSession,
    ctx: OrgContext,
    request: ServiceRequest,
    *,
    kind: FileKind,
    upload: UploadFile,
    client_command_id: uuid.UUID | None,
    note_id: uuid.UUID | None = None,
) -> tuple[EvidenceFile, bool]:
    """Returns (row, created). A repeated ``client_command_id`` returns the original row.

    ``sha256`` is the digest of the *uploaded* bytes: it identifies a retried upload even though
    the stored file is the re-encoded image."""
    data = await _read_limited(upload)
    digest = hashlib.sha256(data).hexdigest()

    if client_command_id is not None:
        existing = (
            await db.execute(
                select(EvidenceFile).where(
                    EvidenceFile.organization_id == ctx.organization_id,
                    EvidenceFile.client_command_id == client_command_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if (
                existing.sha256 != digest
                or existing.service_request_id != request.id
                or existing.kind != kind
                or existing.note_id != note_id
                or existing.uploaded_by_id != ctx.user_id
            ):
                raise ConflictError(
                    "client_command_id was already used with different content",
                    code="IDEMPOTENCY_KEY_REUSED",
                )
            return existing, False

    stored, content_type, ext, width, height = await asyncio.to_thread(_sanitize, data)

    if kind == FileKind.REQUEST_IMAGE:
        # Serialize concurrent uploads on the request row so the limit of 3 cannot be exceeded.
        await db.execute(
            select(ServiceRequest.id).where(ServiceRequest.id == request.id).with_for_update()
        )
        count = (
            await db.execute(
                select(func.count()).where(
                    EvidenceFile.organization_id == ctx.organization_id,
                    EvidenceFile.service_request_id == request.id,
                    EvidenceFile.kind == FileKind.REQUEST_IMAGE,
                )
            )
        ).scalar_one()
        if count >= MAX_REQUEST_IMAGES:
            raise ConflictError(
                f"A request can have at most {MAX_REQUEST_IMAGES} images", code="TOO_MANY_IMAGES"
            )
    elif kind == FileKind.COMPLETION_PHOTO and request.status != RequestStatus.IN_PROGRESS:
        raise ConflictError(
            "Completion photos can only be added while the work is in progress",
            code="INVALID_REQUEST_STATE",
        )

    file_id = uuid.uuid4()
    storage_key = f"{ctx.organization_id}/{file_id}.{ext}"
    path = path_for(storage_key)
    await asyncio.to_thread(_write_atomic, path, stored)
    try:
        row = await _insert_row(
            db,
            ctx,
            request,
            file_id=file_id,
            kind=kind,
            storage_key=storage_key,
            content_type=content_type,
            size=len(stored),
            width=width,
            height=height,
            digest=digest,
            client_command_id=client_command_id,
            note_id=note_id,
        )
        await db.commit()
    except BaseException:
        await db.rollback()
        await asyncio.to_thread(_remove, path)
        raise
    return row, True


async def _insert_row(
    db: AsyncSession,
    ctx: OrgContext,
    request: ServiceRequest,
    *,
    file_id: uuid.UUID,
    kind: FileKind,
    storage_key: str,
    content_type: str,
    size: int,
    width: int,
    height: int,
    digest: str,
    client_command_id: uuid.UUID | None,
    note_id: uuid.UUID | None,
) -> EvidenceFile:
    row = EvidenceFile(
        id=file_id,
        organization_id=ctx.organization_id,
        service_request_id=request.id,
        note_id=note_id,
        uploaded_by_id=ctx.user_id,
        kind=kind,
        original_name="image",  # client names are never stored or used for paths
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=size,
        width=width,
        height=height,
        sha256=digest,
        client_command_id=client_command_id,
    )
    db.add(row)
    record_audit(
        db,
        action="FILE_UPLOADED",
        entity_type="EvidenceFile",
        entity_id=file_id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"request_id": request.id, "kind": kind, "size_bytes": size},
        ip_address=ctx.ip,
    )
    await db.flush()
    return row

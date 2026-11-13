"""Evidence images: upload with validation and authorized download (COMM-05, COMM-06, REQ-01)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select

from app.api.deps import DB, Org
from app.core.exceptions import BusinessRuleError, ForbiddenError, NotFoundError
from app.models import Assignment, EvidenceFile, TechnicianProfile
from app.models.enums import ACTIVE_ASSIGNMENT_STATUSES, FileKind, Role
from app.schemas.requests import FileOut
from app.services.files import path_for, store_image
from app.services.notes import note_for_attachment, visible_files_stmt
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Files"])


@router.post("/requests/{request_id}/files", response_model=FileOut, status_code=201)
async def upload_request_file(
    request_id: uuid.UUID,
    ctx: Org,
    db: DB,
    file: Annotated[UploadFile, File()],
    kind: Annotated[FileKind, Form()],
    client_command_id: Annotated[uuid.UUID | None, Form()] = None,
    note_id: Annotated[uuid.UUID | None, Form()] = None,
):
    """Customers attach up to 3 REQUEST_IMAGEs; the assigned technician adds COMPLETION_PHOTOs;
    the author of a note attaches NOTE_ATTACHMENTs to it (``note_id``).

    ``client_command_id`` makes retries (offline queue) idempotent: a repeat returns the original
    file with 200 instead of creating a second one.
    """
    request = await get_visible_request(db, ctx, request_id)
    if request is None:
        raise NotFoundError("Service request")
    if kind == FileKind.REQUEST_IMAGE:
        if ctx.role != Role.CUSTOMER or request.customer_id != ctx.user_id:
            raise ForbiddenError(
                "Only the request author can attach request images", "INSUFFICIENT_ROLE"
            )
    elif kind == FileKind.COMPLETION_PHOTO:
        if ctx.role != Role.TECHNICIAN:
            raise ForbiddenError(
                "Only the assigned technician can add completion photos", "INSUFFICIENT_ROLE"
            )
        assigned = (
            await db.execute(
                select(Assignment.id)
                .join(
                    TechnicianProfile,
                    (TechnicianProfile.id == Assignment.technician_profile_id)
                    & (TechnicianProfile.organization_id == Assignment.organization_id),
                )
                .where(
                    Assignment.organization_id == ctx.organization_id,
                    Assignment.service_request_id == request.id,
                    TechnicianProfile.user_id == ctx.user_id,
                    Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                )
            )
        ).first()
        if assigned is None:
            raise ForbiddenError("This task is not assigned to you", "NOT_ASSIGNED")
    elif kind == FileKind.NOTE_ATTACHMENT:
        if note_id is None:
            raise BusinessRuleError("note_id is required for a note attachment", "NOTE_REQUIRED")
        await note_for_attachment(db, ctx, request.id, note_id)
    else:  # pragma: no cover - FileKind is closed
        raise ForbiddenError("This file kind cannot be uploaded here", "INSUFFICIENT_ROLE")
    if kind != FileKind.NOTE_ATTACHMENT and note_id is not None:
        raise BusinessRuleError("note_id is only valid for NOTE_ATTACHMENT", "INVALID_NOTE")

    row, created = await store_image(
        db,
        ctx,
        request,
        kind=kind,
        upload=file,
        client_command_id=client_command_id,
        note_id=note_id,
    )
    return JSONResponse(
        FileOut.model_validate(row).model_dump(mode="json"), status_code=201 if created else 200
    )


@router.get("/requests/{request_id}/files", response_model=list[FileOut])
async def list_request_files(request_id: uuid.UUID, ctx: Org, db: DB):
    if await get_visible_request(db, ctx, request_id) is None:
        raise NotFoundError("Service request")
    rows = (
        await db.execute(visible_files_stmt(ctx, request_id).order_by(EvidenceFile.created_at))
    ).scalars()
    return [FileOut.model_validate(r) for r in rows]


@router.get("/files/{file_id}")
async def download_file(file_id: uuid.UUID, ctx: Org, db: DB):
    """Served only through this authenticated endpoint; visibility follows the request's."""
    row = (
        await db.execute(visible_files_stmt(ctx).where(EvidenceFile.id == file_id))
    ).scalar_one_or_none()
    if row is None or await get_visible_request(db, ctx, row.service_request_id) is None:
        raise NotFoundError("File")
    path = path_for(row.storage_key)
    if not path.is_file():
        raise NotFoundError("File")
    response: Response = FileResponse(path, media_type=row.content_type)
    response.headers["Content-Disposition"] = "inline"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, max-age=300"
    return response

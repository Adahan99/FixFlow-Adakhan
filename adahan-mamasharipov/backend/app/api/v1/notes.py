"""Work notes: public/internal, immutable, idempotent by client command id (COMM-01, COMM-02)."""

import uuid

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.deps import DB, Org
from app.core.exceptions import NotFoundError
from app.models import WorkNote
from app.schemas.requests import NoteCreate, NoteOut
from app.services.notes import create_note, visible_notes_stmt
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Notes"])


@router.post("/requests/{request_id}/notes", response_model=NoteOut, status_code=201)
async def post_note(request_id: uuid.UUID, data: NoteCreate, ctx: Org, db: DB):
    """Adds a note. A repeat with the same ``client_command_id`` returns the original note (200);
    the same id with a different body/visibility/request answers 409 IDEMPOTENCY_KEY_REUSED."""
    result = await create_note(
        db,
        ctx,
        request_id,
        client_command_id=data.client_command_id,
        visibility=data.visibility,
        body=data.body,
    )
    body = NoteOut.model_validate(result.note).model_dump(mode="json")
    await db.commit()
    return JSONResponse(body, status_code=201 if result.created else 200)


@router.get("/requests/{request_id}/notes", response_model=list[NoteOut])
async def list_notes(request_id: uuid.UUID, ctx: Org, db: DB):
    """Customers never receive internal notes (COMM-01)."""
    if await get_visible_request(db, ctx, request_id) is None:
        raise NotFoundError("Service request")
    rows = await db.execute(
        visible_notes_stmt(ctx, request_id).order_by(WorkNote.created_at, WorkNote.id)
    )
    return [NoteOut.model_validate(n) for n in rows.scalars()]

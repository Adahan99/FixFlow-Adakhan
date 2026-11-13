"""Immutable work notes with offline-safe idempotency (COMM-01, COMM-02, API-04, MOB-06).

* Customers write and read PUBLIC notes only; staff and the assigned technician may also write
  INTERNAL notes. Attachments of internal notes are hidden from customers like the notes.
* Notes are never updated or deleted (there is no such endpoint).
* ``client_command_id`` is mandatory and UNIQUE per organization in PostgreSQL. The insert uses
  ``ON CONFLICT DO NOTHING``; a repeated delivery returns the original note, the same id with a
  different payload answers 409. This survives restarts and concurrent retries.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import EvidenceFile, WorkNote
from app.models.enums import NoteVisibility, RequestStatus, Role
from app.services.audit import record_audit
from app.services.visibility import get_visible_request

CLOSED_STATUSES = (RequestStatus.CLOSED, RequestStatus.CANCELED)


@dataclass(frozen=True)
class NoteResult:
    note: WorkNote
    created: bool


def visible_notes_stmt(ctx: OrgContext, request_id: uuid.UUID) -> Select:
    stmt = select(WorkNote).where(
        WorkNote.organization_id == ctx.organization_id,
        WorkNote.service_request_id == request_id,
    )
    if ctx.role == Role.CUSTOMER:  # COMM-01
        stmt = stmt.where(WorkNote.visibility == NoteVisibility.PUBLIC)
    return stmt


def visible_files_stmt(ctx: OrgContext, request_id: uuid.UUID | None = None) -> Select:
    """Evidence files the caller may see; request visibility is checked by the caller."""
    stmt = select(EvidenceFile).where(EvidenceFile.organization_id == ctx.organization_id)
    if request_id is not None:
        stmt = stmt.where(EvidenceFile.service_request_id == request_id)
    if ctx.role == Role.CUSTOMER:
        public_notes = select(WorkNote.id).where(
            WorkNote.organization_id == ctx.organization_id,
            WorkNote.visibility == NoteVisibility.PUBLIC,
        )
        stmt = stmt.where(
            or_(EvidenceFile.note_id.is_(None), EvidenceFile.note_id.in_(public_notes))
        )
    return stmt


async def _by_command(db: AsyncSession, ctx: OrgContext, command_id: uuid.UUID) -> WorkNote | None:
    return (
        await db.execute(
            select(WorkNote).where(
                and_(
                    WorkNote.organization_id == ctx.organization_id,
                    WorkNote.client_command_id == command_id,
                )
            )
        )
    ).scalar_one_or_none()


def _same(note: WorkNote, ctx: OrgContext, request_id, visibility, body) -> bool:
    return (
        note.author_id == ctx.user_id
        and note.service_request_id == request_id
        and note.visibility == visibility
        and note.body == body
    )


def _replay(note: WorkNote, ctx: OrgContext, request_id, visibility, body) -> NoteResult:
    if not _same(note, ctx, request_id, visibility, body):
        raise ConflictError(
            "client_command_id was already used for a different note",
            code="IDEMPOTENCY_KEY_REUSED",
        )
    return NoteResult(note, created=False)


async def create_note(
    db: AsyncSession,
    ctx: OrgContext,
    request_id: uuid.UUID,
    *,
    client_command_id: uuid.UUID,
    visibility: NoteVisibility,
    body: str,
) -> NoteResult:
    body = body.strip()
    existing = await _by_command(db, ctx, client_command_id)
    if existing is not None:  # a retry of an already delivered note (MOB-06)
        return _replay(existing, ctx, request_id, visibility, body)

    request = await get_visible_request(db, ctx, request_id)
    if request is None:
        raise NotFoundError("Service request")
    if ctx.role == Role.CUSTOMER and visibility != NoteVisibility.PUBLIC:
        raise ForbiddenError("Customers can only write public notes", "INTERNAL_NOTE_FORBIDDEN")
    if request.status in CLOSED_STATUSES:
        raise ConflictError(
            f"Notes cannot be added to a {request.status.value} request",
            code="REQUEST_CLOSED",
            details={"status": request.status.value},
        )

    note_id = (
        await db.execute(
            insert(WorkNote)
            .values(
                id=uuid.uuid4(),
                organization_id=ctx.organization_id,
                service_request_id=request_id,
                author_id=ctx.user_id,
                visibility=visibility,
                body=body,
                client_command_id=client_command_id,
            )
            .on_conflict_do_nothing(constraint="uq_work_notes_command")
            .returning(WorkNote.id)
        )
    ).scalar_one_or_none()
    if note_id is None:  # a concurrent delivery of the same command won
        await db.rollback()
        existing = await _by_command(db, ctx, client_command_id)
        assert existing is not None
        return _replay(existing, ctx, request_id, visibility, body)

    record_audit(
        db,
        action="NOTE_ADDED",
        entity_type="WorkNote",
        entity_id=note_id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"request_id": request_id, "visibility": visibility.value},
        ip_address=ctx.ip,
    )
    await db.flush()
    note = (await db.execute(select(WorkNote).where(WorkNote.id == note_id))).scalar_one()
    return NoteResult(note, created=True)


async def note_for_attachment(
    db: AsyncSession, ctx: OrgContext, request_id: uuid.UUID, note_id: uuid.UUID
) -> WorkNote:
    """Only the author may attach images to their own note on this request."""
    note = (
        await db.execute(visible_notes_stmt(ctx, request_id).where(WorkNote.id == note_id))
    ).scalar_one_or_none()
    if note is None:
        raise NotFoundError("Note")
    if note.author_id != ctx.user_id:
        raise ForbiddenError("Only the note author can attach files", "NOT_NOTE_AUTHOR")
    return note

import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership
from app.core.database import get_db
from app.models.note import NoteVisibilityEnum, WorkNote
from app.models.organization import OrganizationMembership, RoleEnum
from app.models.request import ServiceRequest
from app.schemas.note import WorkNoteCreate, WorkNoteResponse

router = APIRouter(prefix="/notes", tags=["Work Notes"])


@router.get("/request/{request_id}", response_model=list[WorkNoteResponse])
async def list_notes_for_request(
    request_id: uuid.UUID,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(WorkNote).where(
        WorkNote.service_request_id == request_id,
        WorkNote.organization_id == membership.organization_id,
    )
    # COMM-01: Customer must NOT see internal notes!
    if membership.role == RoleEnum.CUSTOMER:
        stmt = stmt.where(WorkNote.visibility == NoteVisibilityEnum.PUBLIC)

    res = await db.execute(stmt)
    return [WorkNoteResponse.model_validate(n) for n in res.scalars().all()]


@router.post("", response_model=WorkNoteResponse)
async def create_note(
    data: WorkNoteCreate,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Check if idempotent command ID already processed (MOB-06)
    if data.client_command_id:
        stmt_exist = select(WorkNote).where(WorkNote.client_command_id == data.client_command_id)
        existing = (await db.execute(stmt_exist)).scalar_one_or_none()
        if existing:
            return WorkNoteResponse.model_validate(existing)

    # Customer cannot create INTERNAL notes
    visibility = data.visibility
    if membership.role == RoleEnum.CUSTOMER:
        visibility = NoteVisibilityEnum.PUBLIC

    note = WorkNote(
        id=uuid.uuid4(),
        client_command_id=data.client_command_id,
        organization_id=membership.organization_id,
        service_request_id=data.service_request_id,
        author_id=membership.user_id,
        visibility=visibility,
        content=data.content,
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return WorkNoteResponse.model_validate(note)


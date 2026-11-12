import os
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership
from app.core.config import settings
from app.core.database import get_db
from app.models.file import EvidenceFile, FileTypeEnum
from app.models.organization import OrganizationMembership

router = APIRouter(prefix="/files", tags=["Evidence Files"])


@router.post("/upload/{request_id}")
async def upload_file(
    request_id: uuid.UUID,
    file_type: FileTypeEnum,
    file: Annotated[UploadFile, File(...)],
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if file.content_type not in settings.ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image format. Allowed formats: JPEG, PNG, WebP (COMM-05)",
        )

    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size exceeds maximum allowed 10 MiB limit (COMM-05)",
        )

    # Validate image header magic bytes
    if not (
        content.startswith(b"\xff\xd8\xff")
        or content.startswith(b"\x89PNG\r\n\x1a\n")
        or content.startswith(b"RIFF")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupted or invalid image binary payload",
        )

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    file_extension = os.path.splitext(file.filename or "")[1] or ".bin"
    file_id = uuid.uuid4()
    stored_filename = f"{file_id}{file_extension}"
    file_path = os.path.join(settings.UPLOAD_DIR, stored_filename)

    with open(file_path, "wb") as f:
        f.write(content)

    evidence = EvidenceFile(
        id=file_id,
        organization_id=membership.organization_id,
        service_request_id=request_id,
        uploaded_by_id=membership.user_id,
        file_type=file_type,
        file_name=file.filename or "uploaded_image",
        file_path=file_path,
        file_size_bytes=len(content),
        content_type=file.content_type or "application/octet-stream",
    )
    db.add(evidence)
    await db.commit()
    await db.refresh(evidence)

    return {
        "id": evidence.id,
        "file_name": evidence.file_name,
        "file_type": evidence.file_type.value,
        "size_bytes": evidence.file_size_bytes,
    }


@router.get("/{file_id}/download")
async def download_file(
    file_id: uuid.UUID,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(EvidenceFile).where(
        EvidenceFile.id == file_id,
        EvidenceFile.organization_id == membership.organization_id,
    )
    evidence = (await db.execute(stmt)).scalar_one_or_none()
    if not evidence or not os.path.exists(evidence.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    return FileResponse(
        path=evidence.file_path,
        media_type=evidence.content_type,
        filename=evidence.file_name,
    )

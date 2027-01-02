import uuid
from typing import Optional
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import is_locked_demo_account
from app.core.errors import (
    ForbiddenException,
    ResourceNotFoundException,
    ValidationException,
)
from app.models.proof import BillProof
from app.models.user import User
from app.repositories.audit import AuditRepository
from app.schemas.bill import BillProofMetadataResponse

MAX_PROOF_BYTES = 1_048_576  # 1 MB


def sniff_proof_image_type(data: bytes) -> Optional[str]:
    """Identify PNG or JPEG solely by file signature bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


class ProofService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit_repo = AuditRepository(db)

    async def has_proof(self, bill_id: uuid.UUID) -> bool:
        row = (
            await self.db.execute(
                select(BillProof.id).where(BillProof.bill_id == bill_id)
            )
        ).scalar_one_or_none()
        return row is not None

    async def bills_with_proof(self, bill_ids: list) -> set:
        if not bill_ids:
            return set()
        query = select(BillProof.bill_id).where(BillProof.bill_id.in_(bill_ids))
        return set((await self.db.execute(query)).scalars().all())

    async def get_proof(self, bill_id: uuid.UUID) -> BillProof:
        proof = (
            await self.db.execute(
                select(BillProof).where(BillProof.bill_id == bill_id)
            )
        ).scalar_one_or_none()
        if not proof:
            raise ResourceNotFoundException("Receipt proof", "Receipt proof not found")
        return proof

    async def upload_proof(
        self,
        bill_id: uuid.UUID,
        uploader: User,
        file: UploadFile,
        ip_address: Optional[str] = None,
    ) -> BillProofMetadataResponse:
        if is_locked_demo_account(uploader):
            raise ForbiddenException(
                "Demo logins cannot upload receipt images."
            )

        data = await file.read(MAX_PROOF_BYTES + 1)
        if not data:
            raise ValidationException("Receipt image is empty.")
        if len(data) > MAX_PROOF_BYTES:
            raise ValidationException("Receipt image must be 1 MB or smaller.")

        content_type = sniff_proof_image_type(data)
        if not content_type:
            raise ValidationException("Only JPG and PNG images are allowed.")

        existing = (
            await self.db.execute(
                select(BillProof).where(BillProof.bill_id == bill_id)
            )
        ).scalar_one_or_none()

        if existing:
            existing.uploaded_by_user_id = uploader.id
            existing.content_type = content_type
            existing.file_size = len(data)
            existing.file_bytes = data
            proof = existing
        else:
            proof = BillProof(
                bill_id=bill_id,
                uploaded_by_user_id=uploader.id,
                content_type=content_type,
                file_size=len(data),
                file_bytes=data,
            )
            self.db.add(proof)

        await self.db.flush()
        await self.audit_repo.log_action(
            action="BILL_PROOF_UPLOADED",
            entity_type="bill_proof",
            entity_id=str(proof.id),
            user_id=uploader.id,
            metadata_json={
                "bill_id": str(bill_id),
                "content_type": content_type,
                "file_size": len(data),
            },
            ip_address=ip_address,
            commit=False,
        )
        await self.db.commit()
        await self.db.refresh(proof)

        return BillProofMetadataResponse(
            id=proof.id,
            bill_id=proof.bill_id,
            content_type=proof.content_type,
            file_size=proof.file_size,
            created_at=proof.created_at,
        )

    async def delete_proof(
        self, bill_id: uuid.UUID, user: User, ip_address: Optional[str] = None
    ) -> None:
        if is_locked_demo_account(user):
            raise ForbiddenException("Demo logins cannot remove receipt images.")
        proof = await self.get_proof(bill_id)
        await self.db.delete(proof)
        await self.audit_repo.log_action(
            action="BILL_PROOF_DELETED",
            entity_type="bill_proof",
            entity_id=str(proof.id),
            user_id=user.id,
            metadata_json={"bill_id": str(bill_id)},
            ip_address=ip_address,
            commit=False,
        )
        await self.db.commit()

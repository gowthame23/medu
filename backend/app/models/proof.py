import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, LargeBinary, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, utc_now


class BillProof(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "bill_proofs"

    bill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("upcoming_radars.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    uploaded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

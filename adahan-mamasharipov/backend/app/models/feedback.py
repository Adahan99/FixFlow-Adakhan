import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin

if TYPE_CHECKING:
    from app.models.request import ServiceRequest
    from app.models.user import User


class Feedback(Base, UUIDAuditMixin):
    __tablename__ = "feedbacks"
    __table_args__ = (
        UniqueConstraint("service_request_id", name="uq_request_feedback"),
        CheckConstraint("rating >= 1 AND rating <= 5", name="chk_feedback_rating_range"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    service_request: Mapped["ServiceRequest"] = relationship(
        "ServiceRequest", back_populates="feedback"
    )
    customer: Mapped["User"] = relationship("User")

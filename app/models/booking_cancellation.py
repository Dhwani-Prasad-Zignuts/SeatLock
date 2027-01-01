# BookingCancellation stores the request.
from datetime import datetime
from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
)
from app.shared.enums import CancellationStatus

class BookingCancellation(
    Base,
    PrimaryKeyMixin,
    AuditMixin,
):
    __tablename__ = "booking_cancellations"

    __table_args__ = (
        Index("ix_booking_cancellations_booking_id", "booking_id"),
        Index("ix_booking_cancellations_status", "status"),
        Index("ix_booking_cancellations_requested_by", "requested_by"),
    )

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    requested_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    status: Mapped[CancellationStatus] = mapped_column(
        SQLAlchemyEnum(
            CancellationStatus,
            name="cancellation_status",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
        default=CancellationStatus.REQUESTED,
        server_default=text("'requested'"),
    )

    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    decision_reason: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    def __repr__(self):
        return f"<BookingCancellation(id={self.id}, status={self.status})>"

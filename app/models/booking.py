from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
    SoftDeleteMixin,
)
from app.shared.enums import BookingStatus


class Booking(
    Base,
    PrimaryKeyMixin,
    AuditMixin,
    SoftDeleteMixin,
):
    __tablename__ = "bookings"

    __table_args__ = (
        UniqueConstraint(
            "booking_reference",
            name="uq_bookings_booking_reference",
        ),

        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_bookings_user_idempotency_key",
        ),

        Index("ix_bookings_user_id", "user_id"),
        Index("ix_bookings_event_id", "event_id"),
        Index("ix_bookings_status", "status"),
        Index("ix_bookings_expires_at", "expires_at"),

        Index(
            "ix_bookings_event_status",
            "event_id",
            "status",
        ),
    )

    # User who created the booking
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Event for which the booking is created
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Human-readable unique booking reference
    booking_reference: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    # Prevent duplicate booking requests
    idempotency_key: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # Hash of the original booking request
    request_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # Booking lifecycle status
    status: Mapped[BookingStatus] = mapped_column(
        SQLAlchemyEnum(
            BookingStatus,
            name="booking_status",
            values_callable=lambda enum_cls: [
                item.value for item in enum_cls
            ],
            validate_strings=True,
        ),
        nullable=False,
        default=BookingStatus.PENDING,
        server_default=text("'pending'"),
    )

    # Payment deadline / booking expiration
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # Set when payment is successfully confirmed
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Total booking amount
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    # Cancellation details
    cancellation_reason: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    cancelled_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self):
        return (
            f"<Booking("
            f"id={self.id}, "
            f"reference={self.booking_reference}, "
            f"status={self.status})>"
        )

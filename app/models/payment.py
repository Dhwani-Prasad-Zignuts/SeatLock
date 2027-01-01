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
from app.models.base import Base, PrimaryKeyMixin
from app.shared.enums import PaymentStatus

class Payment(Base, PrimaryKeyMixin):
    __tablename__ = "payments"

    __table_args__ = (
        UniqueConstraint(
            "stripe_payment_intent_id",
            name="uq_payments_stripe_payment_intent_id",
        ),
        UniqueConstraint(
            "stripe_checkout_session_id",
            name="uq_payments_stripe_checkout_session_id",
        ),
        UniqueConstraint(
            "booking_id",
            "idempotency_key",
            name="uq_payments_booking_idempotency_key",
        ),
        UniqueConstraint(
            "booking_id",
            "payment_attempt_number",
            name="uq_payments_booking_attempt",
        ),
        Index("ix_payments_booking_id", "booking_id"),
        Index("ix_payments_status", "status"),
    )

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"),
        nullable=False,
    )

    payment_attempt_number: Mapped[int] = mapped_column(
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="stripe",
        server_default=text("'stripe'"),
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="INR",
        server_default=text("'INR'"),
    )

    status: Mapped[PaymentStatus] = mapped_column(
        SQLAlchemyEnum(
            PaymentStatus,
            name="payment_status",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
        default=PaymentStatus.PENDING,
        server_default=text("'pending'"),
    )

    stripe_payment_intent_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    stripe_checkout_session_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    payment_method_type: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    failure_code: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    failure_reason: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=text("now()"),
    )

    def __repr__(self):
        return f"<Payment(id={self.id}, status={self.status})>"

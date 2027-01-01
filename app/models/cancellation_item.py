# CancellationItem identifies the two individual tickets.
from decimal import Decimal
from sqlalchemy import (
    ForeignKey,
    Numeric,
    UniqueConstraint,
    Index,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, PrimaryKeyMixin

class CancellationItem(Base, PrimaryKeyMixin):
    __tablename__ = "cancellation_items"

    __table_args__ = (
        UniqueConstraint(
            "cancellation_id",
            "ticket_id",
            name="uq_cancellation_items_cancellation_ticket",
        ),
        CheckConstraint(
            "refund_amount >= 0",
            name="ck_cancellation_items_refund_nonnegative",
        ),
        Index("ix_cancellation_items_ticket_id", "ticket_id"),
    )

    cancellation_id: Mapped[int] = mapped_column(
        ForeignKey(
            "booking_cancellations.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="RESTRICT"),
        nullable=False,
    )

    refund_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

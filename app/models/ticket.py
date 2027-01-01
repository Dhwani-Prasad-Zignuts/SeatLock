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
from app.models.base import Base, PrimaryKeyMixin
from app.shared.enums import TicketStatus

class Ticket(Base, PrimaryKeyMixin):
    __tablename__ = "tickets"

    __table_args__ = (
        Index("ix_tickets_booking_item_id", "booking_item_id"),
        Index("ix_tickets_status", "status"),
    )

    booking_item_id: Mapped[int] = mapped_column(
        ForeignKey("booking_items.id", ondelete="RESTRICT"),
        nullable=False,
    )

    event_seat_id: Mapped[int | None] = mapped_column(
        ForeignKey("event_seats.id", ondelete="RESTRICT"),
        unique=True,
        nullable=True,
    )

    ticket_number: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
    )

    # Store a hash of the QR token, never the raw token.
    qr_token_hash: Mapped[str] = mapped_column(
        String(256),
        unique=True,
        nullable=False,
    )

    status: Mapped[TicketStatus] = mapped_column(
        SQLAlchemyEnum(
            TicketStatus,
            name="ticket_status",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
        default=TicketStatus.VALID,
        server_default=text("'valid'"),
    )

    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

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

    revocation_reason: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    def __repr__(self):
        return f"<Ticket(id={self.id}, ticket_number={self.ticket_number})>"

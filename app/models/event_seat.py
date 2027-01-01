# Stores event-specific seat availability and pricing

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
)
from app.shared.enums import EventSeatStatus


class EventSeat(Base, PrimaryKeyMixin, AuditMixin):
    __tablename__ = "event_seats"

    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "venue_seat_id",
            name="uq_event_seat",
        ),
        Index(
            "ix_event_seats_event_status",
            "event_id",
            "status",
        ),
        Index("ix_event_seats_booking_id", "booking_id"),
        Index("ix_event_seats_hold_expires_at", "hold_expires_at"),
    )

    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
    )

    venue_seat_id: Mapped[int] = mapped_column(
        ForeignKey("venue_seats.id", ondelete="RESTRICT"),
        nullable=False,
    )

    ticket_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("ticket_types.id", ondelete="RESTRICT"),
        nullable=True,
    )

    booking_id: Mapped[int | None] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"),
        nullable=True,
    )

    status: Mapped[EventSeatStatus] = mapped_column(
        SAEnum(
            EventSeatStatus,
            name="event_seat_status",
            values_callable=lambda enum_cls: [
                item.value for item in enum_cls
            ],
            native_enum=True,
        ),
        nullable=False,
        default=EventSeatStatus.AVAILABLE,
        server_default="available",
        index=True,
    )

    hold_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def __repr__(self):
        return (
            f"<EventSeat(id={self.id}, event={self.event_id}, "
            f"status={self.status})>"
        )

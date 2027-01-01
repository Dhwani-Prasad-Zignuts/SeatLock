# BookingItem stores the individual ticket types and quantities included in that booking.
from decimal import Decimal
from sqlalchemy import (
    ForeignKey,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class BookingItem(Base):
    __tablename__ = "booking_items"

    __table_args__ = (
        UniqueConstraint(
            "booking_id",
            "ticket_type_id",
            name="uq_booking_items_booking_ticket_type",
        ),

        CheckConstraint(
            "quantity > 0",
            name="ck_booking_items_quantity_positive",
        ),

        CheckConstraint(
            "unit_price >= 0",
            name="ck_booking_items_unit_price_nonnegative",
        ),

        Index(
            "ix_booking_items_booking_id",
            "booking_id",
        ),

        Index(
            "ix_booking_items_ticket_type_id",
            "ticket_type_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False,
    )

    ticket_type_id: Mapped[int] = mapped_column(
        ForeignKey("ticket_types.id", ondelete="RESTRICT"),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    def __repr__(self):
        return (
            f"<BookingItem("
            f"id={self.id}, "
            f"booking_id={self.booking_id}, "
            f"ticket_type_id={self.ticket_type_id}, "
            f"quantity={self.quantity})>"
        )

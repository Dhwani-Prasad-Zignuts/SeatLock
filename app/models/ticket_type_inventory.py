# Stores ticket type quantity and availability

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TicketTypeInventory(Base):
    __tablename__ = "ticket_type_inventory"

    __table_args__ = (
        CheckConstraint(
            "capacity >= 0",
            name="ck_inventory_capacity_nonnegative",
        ),
        CheckConstraint(
            "held_quantity >= 0",
            name="ck_inventory_held_nonnegative",
        ),
        CheckConstraint(
            "sold_quantity >= 0",
            name="ck_inventory_sold_nonnegative",
        ),
        CheckConstraint(
            "held_quantity + sold_quantity <= capacity",
            name="ck_inventory_capacity_limit",
        ),
    )

    ticket_type_id: Mapped[int] = mapped_column(
        ForeignKey("ticket_types.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    capacity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    held_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    sold_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

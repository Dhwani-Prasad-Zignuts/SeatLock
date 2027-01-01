# Stores individual physical seats

from sqlalchemy import (
    Boolean,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
)


class VenueSeat(Base, PrimaryKeyMixin, AuditMixin):
    __tablename__ = "venue_seats"

    __table_args__ = (
        UniqueConstraint(
            "section_id",
            "row_name",
            "seat_number",
            name="uq_venue_seat_location",
        ),
    )

    section_id: Mapped[int] = mapped_column(
        ForeignKey("venue_sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    row_name: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    seat_number: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    def __repr__(self):
        return (
            f"<VenueSeat(id={self.id}, "
            f"row={self.row_name}, seat={self.seat_number})>"
        )

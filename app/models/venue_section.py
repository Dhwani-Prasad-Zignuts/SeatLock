# Stores sections inside a venue

from sqlalchemy import (
    Boolean,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
    SoftDeleteMixin,
)


class VenueSection(
    Base,
    PrimaryKeyMixin,
    AuditMixin,
    SoftDeleteMixin,
):
    __tablename__ = "venue_sections"

    __table_args__ = (
        UniqueConstraint(
            "venue_id",
            "name",
            name="uq_venue_sections_venue_name",
        ),
    )

    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    def __repr__(self):
        return f"<VenueSection(id={self.id}, name={self.name})>"

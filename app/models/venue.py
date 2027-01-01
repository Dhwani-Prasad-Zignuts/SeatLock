from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
    SoftDeleteMixin,
)

class Venue(Base, PrimaryKeyMixin, AuditMixin, SoftDeleteMixin):
    __tablename__ = "venues"

    name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )

    address: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    city: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    state: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    country: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    postal_code: Mapped[str | None] = mapped_column(
        String(16),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    def __repr__(self):
        return f"<Venue(id={self.id}, name={self.name})>"

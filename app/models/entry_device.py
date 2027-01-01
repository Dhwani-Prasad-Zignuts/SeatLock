from datetime import datetime
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
)


class EntryDevice(
    Base,
    PrimaryKeyMixin,
    AuditMixin,
):
    __tablename__ = "entry_devices"

    __table_args__ = (
        Index("ix_entry_devices_event_id", "event_id"),
        Index("ix_entry_devices_gate_id", "gate_id"),
        Index("ix_entry_devices_is_active", "is_active"),
    )

    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
    )

    gate_id: Mapped[int] = mapped_column(
        ForeignKey("event_gates.id", ondelete="RESTRICT"),
        nullable=False,
    )

    device_identifier: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
    )

    device_name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    device_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    registered_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    def __repr__(self):
        return f"<EntryDevice(id={self.id}, name={self.device_name})>"

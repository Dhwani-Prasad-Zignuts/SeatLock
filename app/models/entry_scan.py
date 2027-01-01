from datetime import datetime
from uuid import UUID
from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, PrimaryKeyMixin
from app.shared.enums import EntryScanResult

class EntryScan(Base, PrimaryKeyMixin):
    __tablename__ = "entry_scans"

    __table_args__ = (
        UniqueConstraint(
            "scan_reference",
            name="uq_entry_scans_scan_reference",
        ),
        Index("ix_entry_scans_ticket_id", "ticket_id"),
        Index("ix_entry_scans_event_id", "event_id"),
        Index("ix_entry_scans_scanned_by", "scanned_by"),
        Index("ix_entry_scans_gate_id", "gate_id"),
        Index("ix_entry_scans_device_id", "device_id"),
        Index(
            "ix_entry_scans_event_scanned_at",
            "event_id",
            "scanned_at",
        ),
    )

    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="RESTRICT"),
        nullable=False,
    )

    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
    )

    scanned_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    gate_id: Mapped[int | None] = mapped_column(
        ForeignKey("event_gates.id", ondelete="SET NULL"),
        nullable=True,
    )

    device_id: Mapped[int | None] = mapped_column(
        ForeignKey("entry_devices.id", ondelete="SET NULL"),
        nullable=True,
    )

    scan_reference: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
        unique=True,
    )

    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    result: Mapped[EntryScanResult] = mapped_column(
        SQLAlchemyEnum(
            EntryScanResult,
            name="entry_scan_result",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
    )

    rejection_reason: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    def __repr__(self):
        return f"<EntryScan(id={self.id}, result={self.result})>"

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import (
    Base,
    PrimaryKeyMixin,
    AuditMixin,
)


class EventGate(
    Base,
    PrimaryKeyMixin,
    AuditMixin,
):
    __tablename__ = "event_gates"

    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "code",
            name="uq_event_gates_event_code",
        ),
        Index("ix_event_gates_event_id", "event_id"),
    )

    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    def __repr__(self):
        return f"<EventGate(id={self.id}, name={self.name})>"

from datetime import datetime, timezone
from sqlalchemy import (
    Integer,
    String,
    DateTime,
    ForeignKey,
    Index,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class AuthSecurityEvent(Base):
    __tablename__ = "auth_security_events"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    event_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False
    )

    email: Mapped[str | None] = mapped_column(
        String(256),
        nullable=True
    )

    ip_address: Mapped[str | None] = mapped_column(
        String(45),
        nullable=True
    )

    user_agent: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True
    )

    details: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        Index(
            "ix_auth_security_events_type_created",
            "event_type",
            "created_at"
        ),
        Index(
            "ix_auth_security_events_email_created",
            "email",
            "created_at"
        ),
    )
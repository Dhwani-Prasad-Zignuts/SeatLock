# Stores Stripe webhook event records
from datetime import datetime
from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Boolean,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, PrimaryKeyMixin
from app.shared.enums import WebhookStatus

class WebhookEvent(Base, PrimaryKeyMixin):
    __tablename__ = "webhook_events"

    __table_args__ = (
        Index("ix_webhook_events_payment_id", "payment_id"),
        Index("ix_webhook_events_processing_status", "processing_status"),
        Index("ix_webhook_events_next_retry_at", "next_retry_at"),
        Index("ix_webhook_events_created_at", "created_at"),
    )

    stripe_event_id: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    payment_id: Mapped[int | None] = mapped_column(
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
    )

    processing_status: Mapped[WebhookStatus] = mapped_column(
        SQLAlchemyEnum(
            WebhookStatus,
            name="webhook_status",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
        default=WebhookStatus.PENDING,
        server_default=text("'pending'"),
    )

    payload: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    last_error: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    stripe_event_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    livemode: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=text("now()"),
    )

    def __repr__(self):
        return f"<WebhookEvent(id={self.id}, stripe_event_id={self.stripe_event_id})>"

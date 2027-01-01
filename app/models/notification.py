from datetime import datetime
from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, PrimaryKeyMixin
from app.shared.enums import (
    NotificationStatus,
    NotificationDeliveryStatus,
)


class Notification(Base, PrimaryKeyMixin):
    __tablename__ = "notifications"

    __table_args__ = (
        Index("ix_notifications_user_id", "user_id"),
        Index(
            "ix_notifications_user_status",
            "user_id",
            "status",
        ),
        Index(
            "ix_notifications_delivery_status",
            "delivery_status",
        ),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[NotificationStatus] = mapped_column(
        SQLAlchemyEnum(
            NotificationStatus,
            name="notification_status",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
        default=NotificationStatus.UNREAD,
        server_default=text("'unread'"),
    )

    delivery_status: Mapped[NotificationDeliveryStatus] = mapped_column(
        SQLAlchemyEnum(
            NotificationDeliveryStatus,
            name="notification_delivery_status",
            values_callable=lambda cls: [item.value for item in cls],
            validate_strings=True,
        ),
        nullable=False,
        default=NotificationDeliveryStatus.PENDING,
        server_default=text("'pending'"),
    )

    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    failure_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    def __repr__(self):
        return f"<Notification(id={self.id}, status={self.status})>"

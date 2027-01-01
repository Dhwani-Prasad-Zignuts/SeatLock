from datetime import datetime

from sqlalchemy import Boolean, Enum as SAEnum, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    TimestampMixin,
    AuditMixin,
    SoftDeleteMixin,
)
from app.shared.enums import OrganizationStatus


class Organization(Base, PrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(128), nullable=False)

    email: Mapped[str | None] = mapped_column(
        String(256),
        nullable=True,
    )

    status: Mapped[OrganizationStatus] = mapped_column(
        SAEnum(
            OrganizationStatus,
            name="organization_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=OrganizationStatus.PENDING,
        server_default=OrganizationStatus.PENDING.value,
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )
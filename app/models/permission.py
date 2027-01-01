from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    TimestampMixin,
    AuditMixin,
)


class Module(Base, PrimaryKeyMixin, TimestampMixin, AuditMixin):
    __tablename__ = "modules"

    name: Mapped[str] = mapped_column(String(64), nullable=False)

    code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
    )

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )


class Permission(Base, PrimaryKeyMixin, TimestampMixin, AuditMixin):
    __tablename__ = "permissions"

    module_id: Mapped[int] = mapped_column(
        ForeignKey("modules.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(64), nullable=False)

    code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
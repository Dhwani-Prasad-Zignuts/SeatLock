from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    TimestampMixin,
    AuditMixin,
    SoftDeleteMixin,
)


class Role(Base, PrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    __tablename__ = "roles"

    organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )

    name: Mapped[str] = mapped_column(String(64), nullable=False)

    code: Mapped[str] = mapped_column(String(32), nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_system: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    __table_args__ = (
        Index(
            "uq_roles_global_code",
            "code",
            unique=True,
            postgresql_where=organization_id.is_(None),
        ),
        Index(
            "uq_roles_organization_code",
            "organization_id",
            "code",
            unique=True,
            postgresql_where=organization_id.is_not(None),
        ),
        # Target of the foreign key on organization_members.
        UniqueConstraint(
            "id",
            "organization_id",
            name="uq_roles_id_organization",
        ),
    )
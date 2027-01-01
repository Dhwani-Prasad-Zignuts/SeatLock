from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    PrimaryKeyMixin,
    TimestampMixin,
    AuditMixin,
    SoftDeleteMixin,
)


class OrganizationMember(
    Base,
    PrimaryKeyMixin,
    TimestampMixin,
    AuditMixin,
    SoftDeleteMixin,
):
    __tablename__ = "organization_members"

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "user_id",
            name="uq_organization_member",
        ),
        # The role must belong to the same organization. This also rules
        # out global roles, which have no organization.
        ForeignKeyConstraint(
            ["role_id", "organization_id"],
            ["roles.id", "roles.organization_id"],
            name="fk_organization_members_role_same_organization",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_organization_members_org_active",
            "organization_id",
            "is_active",
        ),
        Index("ix_organization_members_user", "user_id"),
        Index("ix_organization_members_role", "role_id"),
    )
"""
Authorization engine.

Every check reads the database, so a revoked role or permission stops
working on the next request.

Other modules should use:
- require_permission / require_global_permission (app.dependencies)
  to protect routes.
- authorize_organization and authorize_resource (below) in services.
"""

from datetime import datetime
from typing import Protocol, TypeVar

from fastapi import HTTPException, status
from sqlalchemy import exists, select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac_catalog import (
    CROSS_ORGANIZATION_PERMISSION_CODES,
    ORGANIZATION_PERMISSION_CODES,
    PLATFORM_ADMIN_ROLE,
)
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.permission import Permission, Module
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user import User
from app.models.user_role import UserRole
from app.shared.enums import OrganizationStatus


def _role_grants_permission() -> tuple:
    """
    Conditions joining an active role to its active permissions.
    """

    return (
        Role.is_active.is_(True),
        Role.deleted_at.is_(None),

        RolePermission.role_id == Role.id,

        Permission.id == RolePermission.permission_id,
        Permission.is_active.is_(True),

        Module.id == Permission.module_id,
        Module.is_active.is_(True),
    )


def _active_user(user_id: int) -> tuple:
    return (
        User.id == user_id,
        User.is_active.is_(True),
        User.deleted_at.is_(None),
    )


def _global_grant(user_id: int) -> tuple:
    """
    Conditions for permissions held through an active global role.
    """

    return (
        *_active_user(user_id),

        UserRole.user_id == User.id,
        UserRole.is_active.is_(True),

        Role.id == UserRole.role_id,
        Role.organization_id.is_(None),

        *_role_grants_permission(),
    )


def _cross_organization_grant(user_id: int) -> tuple:
    """
    Conditions for global permissions that also apply
    inside every organization.
    """

    return (
        *_global_grant(user_id),
        Permission.code.in_(CROSS_ORGANIZATION_PERMISSION_CODES),
    )


def _organization_grant(user_id: int, organization_id: int) -> tuple:
    """
    Conditions for permissions held through an active membership
    in an active organization.
    """

    return (
        *_active_user(user_id),

        Organization.id == organization_id,
        Organization.status == OrganizationStatus.ACTIVE,
        Organization.is_active.is_(True),
        Organization.deleted_at.is_(None),

        OrganizationMember.organization_id == Organization.id,
        OrganizationMember.user_id == User.id,
        OrganizationMember.is_active.is_(True),
        OrganizationMember.deleted_at.is_(None),

        Role.id == OrganizationMember.role_id,
        Role.organization_id == Organization.id,

        *_role_grants_permission(),

        # A platform-only permission never works through an organization
        # role, even if a bad mapping exists in the database.
        Permission.code.in_(ORGANIZATION_PERMISSION_CODES),
    )


async def _exists(db: AsyncSession, *conditions) -> bool:
    return bool(await db.scalar(select(exists().where(*conditions))))


# --------------------------------------------------
# PERMISSION CHECKS
# --------------------------------------------------

async def has_global_permission(
    db: AsyncSession,
    user_id: int,
    permission_code: str,
) -> bool:
    """
    Check whether the user has a permission through
    an active global role.
    """

    return await _exists(
        db,
        *_global_grant(user_id),
        Permission.code == permission_code,
    )


async def has_organization_permission(
    db: AsyncSession,
    user_id: int,
    organization_id: int,
    permission_code: str,
) -> bool:
    """
    Check whether the user has a permission through
    their active membership in a particular organization.
    """

    return await _exists(
        db,
        *_organization_grant(user_id, organization_id),
        Permission.code == permission_code,
    )


async def has_permission(
    db: AsyncSession,
    user_id: int,
    organization_id: int,
    permission_code: str,
) -> bool:
    """
    Check organization permission first, then global roles.

    A global role only counts here for the permissions marked
    cross_organization in the catalog.
    """

    if await has_organization_permission(
        db=db,
        user_id=user_id,
        organization_id=organization_id,
        permission_code=permission_code,
    ):
        return True

    return await _exists(
        db,
        *_cross_organization_grant(user_id),
        Permission.code == permission_code,
    )


async def is_platform_admin(db: AsyncSession, user_id: int) -> bool:

    return await _exists(
        db,
        *_active_user(user_id),
        UserRole.user_id == User.id,
        UserRole.is_active.is_(True),
        Role.id == UserRole.role_id,
        Role.code == PLATFORM_ADMIN_ROLE,
        Role.organization_id.is_(None),
        Role.is_active.is_(True),
        Role.deleted_at.is_(None),
    )


# --------------------------------------------------
# EFFECTIVE PERMISSIONS
# --------------------------------------------------

async def get_effective_permission_ids(
    db: AsyncSession,
    user_id: int,
    organization_id: int,
) -> set[int]:
    """
    IDs of every permission the user can use in an organization,
    through their membership or through a global role.
    """

    result = await db.scalars(
        union(
            select(Permission.id).where(
                *_organization_grant(user_id, organization_id)
            ),
            select(Permission.id).where(
                *_cross_organization_grant(user_id)
            ),
        )
    )

    return set(result.all())


async def get_global_permission_ids(
    db: AsyncSession,
    user_id: int,
) -> set[int]:
    """
    IDs of every permission the user holds through global roles.
    """

    result = await db.scalars(
        select(Permission.id).where(*_global_grant(user_id))
    )

    return set(result.all())


async def get_active_role_permission_ids(
    db: AsyncSession,
    role_ids: set[int],
) -> set[int]:
    """
    IDs of the working permissions of these roles together.
    """

    result = await db.scalars(
        select(Permission.id).where(
            Role.id.in_(role_ids),
            *_role_grants_permission(),
        )
    )

    return set(result.all())


# --------------------------------------------------
# AUTHORIZATION FOR OTHER MODULES
# --------------------------------------------------

async def authorize_organization(
    db: AsyncSession,
    user_id: int,
    organization_id: int,
    permission_code: str,
) -> None:
    """
    Raise 403 unless the user has the permission in the organization.
    """

    if not await has_permission(
        db=db,
        user_id=user_id,
        organization_id=organization_id,
        permission_code=permission_code,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )


class OrganizationResource(Protocol):
    """Anything owned by an organization, such as an event."""

    organization_id: int


ResourceT = TypeVar("ResourceT", bound=OrganizationResource)


async def authorize_resource(
    db: AsyncSession,
    user_id: int,
    resource: ResourceT | None,
    permission_code: str,
    not_found_detail: str = "Resource not found.",
) -> ResourceT:
    """
    Check a permission against the organization that owns the resource,
    and return the resource.

    Load the resource by its ID and pass it here. The organization comes
    from the resource itself, never from the request, so a permission in
    one organization can't be used on a resource of another.

    Resources the user has no relation to look the same as missing ones,
    so IDs can't be probed across organizations.
    """

    not_found = HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=not_found_detail,
    )

    if resource is None:
        raise not_found

    deleted_at: datetime | None = getattr(resource, "deleted_at", None)

    if deleted_at is not None:
        raise not_found

    if await has_permission(
        db=db,
        user_id=user_id,
        organization_id=resource.organization_id,
        permission_code=permission_code,
    ):
        return resource

    is_member = await _exists(
        db,
        OrganizationMember.organization_id == resource.organization_id,
        OrganizationMember.user_id == user_id,
        OrganizationMember.is_active.is_(True),
        OrganizationMember.deleted_at.is_(None),
    )

    if not is_member:
        raise not_found

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to perform this action.",
    )

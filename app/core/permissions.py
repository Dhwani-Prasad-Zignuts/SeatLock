# Authorization checks
# Only event organizers can edit their events
from sqlalchemy import exists, select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.permission import Permission, Module
from app.models.role import Role
from app.models.role_permission import RolePermission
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


def _global_grant(user_id: int) -> tuple:
    """
    Conditions for permissions held through an active global role.
    """

    return (
        UserRole.user_id == user_id,
        UserRole.is_active.is_(True),

        Role.id == UserRole.role_id,
        Role.organization_id.is_(None),

        *_role_grants_permission(),
    )


def _organization_grant(user_id: int, organization_id: int) -> tuple:
    """
    Conditions for permissions held through an active membership
    in an active organization.
    """

    return (
        Organization.id == organization_id,
        Organization.status == OrganizationStatus.ACTIVE,
        Organization.is_active.is_(True),
        Organization.deleted_at.is_(None),

        OrganizationMember.organization_id == Organization.id,
        OrganizationMember.user_id == user_id,
        OrganizationMember.is_active.is_(True),
        OrganizationMember.deleted_at.is_(None),

        Role.id == OrganizationMember.role_id,
        Role.organization_id == Organization.id,

        *_role_grants_permission(),
    )


async def has_global_permission(
    db: AsyncSession,
    user_id: int,
    permission_code: str,
) -> bool:
    """
    Check whether the user has a permission through
    an active global role.
    """

    result = await db.scalar(
        select(
            exists().where(
                *_global_grant(user_id),
                Permission.code == permission_code,
            )
        )
    )

    return bool(result)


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

    result = await db.scalar(
        select(
            exists().where(
                *_organization_grant(user_id, organization_id),
                Permission.code == permission_code,
            )
        )
    )

    return bool(result)


async def has_permission(
    db: AsyncSession,
    user_id: int,
    organization_id: int,
    permission_code: str,
) -> bool:
    """
    Check organization permission first.
    If not available, check global permission.

    This allows platform-level users to access
    organization-scoped operations when explicitly granted.
    """

    organization_access = await has_organization_permission(
        db=db,
        user_id=user_id,
        organization_id=organization_id,
        permission_code=permission_code,
    )

    if organization_access:
        return True

    return await has_global_permission(
        db=db,
        user_id=user_id,
        permission_code=permission_code,
    )


async def get_effective_permission_ids(
    db: AsyncSession,
    user_id: int,
    organization_id: int,
) -> set[int]:
    """
    IDs of every permission the user holds in an organization,
    through their membership or through a global role.
    """

    result = await db.scalars(
        union(
            select(Permission.id).where(
                *_organization_grant(user_id, organization_id)
            ),
            select(Permission.id).where(
                *_global_grant(user_id)
            ),
        )
    )

    return set(result.all())

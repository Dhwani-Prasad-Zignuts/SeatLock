from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import authorize_organization
from app.core.rbac_catalog import (
    ASSIGNABLE_PERMISSION_CODES,
    RESERVED_ROLE_CODES,
)
from app.models.organization import Organization
from app.models.permission import Module, Permission
from app.models.role import Role
from app.modules.audit.service import Actor, record_audit
from app.modules.roles.delegation import deny_escalation, holds_permissions
from app.modules.roles.repository import RoleRepository


async def get_organization_or_404(
    db: AsyncSession,
    organization_id: int,
    lock: bool = False,
) -> Organization:

    organization = await RoleRepository.get_organization(
        db,
        organization_id,
        lock=lock,
    )

    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )

    return organization


async def lock_organization_for_role_change(
    db: AsyncSession,
    organization_id: int,
    actor: Actor,
) -> None:
    """
    Start a role change in an organization.

    The organization row is the common lock for every role change, so
    checks made after this call can't be outdated by a parallel change.
    """

    await get_organization_or_404(db, organization_id, lock=True)

    # The actor may have lost their role while waiting for the lock.
    await authorize_organization(
        db=db,
        user_id=actor.user_id,
        organization_id=organization_id,
        permission_code="roles.manage",
    )


async def get_role_or_404(
    db: AsyncSession,
    organization_id: int,
    role_id: int,
) -> Role:

    role = await RoleRepository.get_by_id(db, role_id, organization_id)

    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found.",
        )

    return role


def role_snapshot(role: Role) -> dict[str, Any]:
    return {
        "organization_id": role.organization_id,
        "name": role.name,
        "code": role.code,
        "description": role.description,
        "is_active": role.is_active,
    }


class RoleService:

    # --------------------------------------------------
    # PERMISSION CATALOG
    # --------------------------------------------------

    @staticmethod
    async def list_modules(db: AsyncSession) -> list[Module]:
        return await RoleRepository.get_active_modules(db)

    @staticmethod
    async def list_permissions(db: AsyncSession) -> list[Permission]:
        return await RoleRepository.get_active_permissions(db)

    # --------------------------------------------------
    # READ ROLES
    # --------------------------------------------------

    @staticmethod
    async def list_roles(
        db: AsyncSession,
        organization_id: int,
    ) -> list[Role]:

        await get_organization_or_404(db, organization_id)

        return await RoleRepository.get_all_by_organization(
            db,
            organization_id,
        )

    @staticmethod
    async def get_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
    ) -> dict[str, Any]:

        await get_organization_or_404(db, organization_id)

        role = await get_role_or_404(db, organization_id, role_id)

        permissions = await RoleRepository.get_role_permissions(
            db,
            role.id,
        )

        return {
            "id": role.id,
            "organization_id": role.organization_id,
            "name": role.name,
            "code": role.code,
            "description": role.description,
            "is_system": role.is_system,
            "is_active": role.is_active,
            "permissions": permissions,
        }

    @staticmethod
    async def get_role_permissions(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
    ) -> list[Permission]:

        await get_organization_or_404(db, organization_id)

        role = await get_role_or_404(db, organization_id, role_id)

        return await RoleRepository.get_role_permissions(db, role.id)

    # --------------------------------------------------
    # CREATE CUSTOM ROLE
    # --------------------------------------------------

    @staticmethod
    async def create_role(
        db: AsyncSession,
        organization_id: int,
        name: str,
        code: str,
        description: str | None,
        actor: Actor,
    ) -> Role:

        await lock_organization_for_role_change(db, organization_id, actor)

        if code in RESERVED_ROLE_CODES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This role code is reserved for a system role.",
            )

        existing_role = await RoleRepository.get_by_code(
            db,
            code,
            organization_id,
        )

        if existing_role:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A role with this code already exists.",
            )

        role = Role(
            organization_id=organization_id,
            name=name,
            code=code,
            description=description,
            is_system=False,
            is_active=True,
            created_by=actor.user_id,
        )

        try:
            await RoleRepository.create(db, role)

            record_audit(
                db,
                actor,
                action="role.created",
                entity_type="role",
                entity_id=role.id,
                new_values=role_snapshot(role),
            )

            await db.commit()

        except IntegrityError as exc:
            await db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Role creation conflicts with an existing record.",
            ) from exc

        return role

    # --------------------------------------------------
    # UPDATE CUSTOM ROLE
    # --------------------------------------------------

    @staticmethod
    async def _get_custom_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        system_role_detail: str,
    ) -> Role:

        role = await get_role_or_404(db, organization_id, role_id)

        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=system_role_detail,
            )

        return role

    @staticmethod
    async def _ensure_unused(db: AsyncSession, role: Role) -> None:

        if await RoleRepository.has_active_members(db, role.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "This role is assigned to active members. "
                    "Reassign or deactivate those memberships first."
                ),
            )

    @staticmethod
    async def update_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        changes: dict[str, Any],
        actor: Actor,
    ) -> Role:
        """
        changes holds only the fields sent by the client: name,
        description and is_active. A description of None clears it.
        """

        await lock_organization_for_role_change(db, organization_id, actor)

        role = await RoleService._get_custom_role(
            db,
            organization_id,
            role_id,
            "System roles cannot be modified.",
        )

        before = role_snapshot(role)

        changes = {
            field: value
            for field, value in changes.items()
            if value != before[field]
            and (value is not None or field == "description")
        }

        if not changes:
            return role

        if changes.get("is_active") is False:
            await RoleService._ensure_unused(db, role)

        for field, value in changes.items():
            setattr(role, field, value)

        role.updated_by = actor.user_id

        if "is_active" not in changes:
            action = "role.updated"
        elif role.is_active:
            action = "role.activated"
        else:
            action = "role.deactivated"

        record_audit(
            db,
            actor,
            action=action,
            entity_type="role",
            entity_id=role.id,
            old_values=before,
            new_values=role_snapshot(role),
        )

        await db.commit()

        return role

    @staticmethod
    async def deactivate_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        actor: Actor,
    ) -> None:
        """
        Roles are never deleted, because old records refer to them.
        """

        await RoleService.update_role(
            db=db,
            organization_id=organization_id,
            role_id=role_id,
            changes={"is_active": False},
            actor=actor,
        )

    # --------------------------------------------------
    # REPLACE ROLE PERMISSIONS
    # --------------------------------------------------

    @staticmethod
    async def update_role_permissions(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        permission_ids: list[int],
        actor: Actor,
    ) -> dict[str, Any]:

        await lock_organization_for_role_change(db, organization_id, actor)

        role = await RoleService._get_custom_role(
            db,
            organization_id,
            role_id,
            "System role permissions cannot be modified.",
        )

        if not role.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot modify permissions of an inactive role.",
            )

        requested_ids = set(permission_ids)

        permissions = await RoleRepository.lock_active_permissions(
            db,
            requested_ids,
        )

        if len(permissions) != len(requested_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more permission IDs are invalid or inactive.",
            )

        requested = {
            permission.id: permission.code for permission in permissions
        }

        attempted = {
            "organization_id": organization_id,
            "permissions": sorted(requested.values()),
        }

        if not ASSIGNABLE_PERMISSION_CODES.issuperset(requested.values()):
            await deny_escalation(
                db,
                actor,
                "One or more permissions cannot be added to custom roles.",
                role_id=role.id,
                attempted=attempted,
            )

        # Permissions already on the role may stay, even if the actor
        # doesn't hold them.
        current = await RoleRepository.get_mapped_permissions(db, role.id)

        added_ids = requested.keys() - current.keys()
        removed_ids = current.keys() - requested.keys()

        if not await holds_permissions(
            db,
            actor,
            added_ids,
            organization_id,
        ):
            await deny_escalation(
                db,
                actor,
                "You cannot grant permissions that you do not have.",
                role_id=role.id,
                attempted=attempted,
            )

        if added_ids or removed_ids:

            await RoleRepository.change_permissions(
                db,
                role.id,
                added_ids=added_ids,
                removed_ids=removed_ids,
            )

            role.updated_by = actor.user_id

            record_audit(
                db,
                actor,
                action="role.permissions_replaced",
                entity_type="role",
                entity_id=role.id,
                old_values={
                    "organization_id": organization_id,
                    "permissions": sorted(current.values()),
                },
                new_values={
                    **attempted,
                    "added": sorted(requested[i] for i in added_ids),
                    "removed": sorted(current[i] for i in removed_ids),
                },
            )

        await db.commit()

        return {
            "message": "Role permissions updated successfully.",
            "role_id": role.id,
            "permission_ids": sorted(requested_ids),
        }

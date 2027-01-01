from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from fastapi import HTTPException, status

from app.core.permissions import get_effective_permission_ids

from app.models.role import Role
from app.models.organization import Organization

from app.modules.roles.repository import RoleRepository


class RoleService:

    # --------------------------------------------------
    # LIST ROLES
    # --------------------------------------------------

    @staticmethod
    async def list_roles(
        db: AsyncSession,
        organization_id: int,
    ) -> list[Role]:

        organization = await db.get(
            Organization,
            organization_id,
        )

        if organization is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
            )

        return await RoleRepository.get_all_by_organization(
            db,
            organization_id,
        )

    # --------------------------------------------------
    # GET ROLE DETAILS
    # --------------------------------------------------

    @staticmethod
    async def get_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
    ):

        role = await RoleRepository.get_by_id(
            db,
            role_id,
            organization_id,
        )

        if role is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found.",
            )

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
    ) -> Role:

        organization = await db.get(
            Organization,
            organization_id,
        )

        if organization is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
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
        )

        try:
            await RoleRepository.create(db, role)
            await db.commit()
            await db.refresh(role)

            return role

        except IntegrityError as exc:
            await db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Role creation conflicts with an existing record.",
            ) from exc

    # --------------------------------------------------
    # UPDATE CUSTOM ROLE
    # --------------------------------------------------

    @staticmethod
    async def update_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> Role:

        role = await RoleRepository.get_by_id(
            db,
            role_id,
            organization_id,
        )

        if role is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found.",
            )

        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="System roles cannot be modified.",
            )

        if name is not None:
            role.name = name

        if description is not None:
            role.description = description

        if is_active is not None:

            if not is_active:
                has_members = await RoleRepository.has_active_members(
                    db,
                    role.id,
                )

                if has_members:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "This role is assigned to active members. "
                            "Reassign or deactivate those memberships first."
                        ),
                    )

            role.is_active = is_active

        try:
            await RoleRepository.save(db, role)
            await db.commit()
            await db.refresh(role)

            return role

        except IntegrityError as exc:
            await db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to update role due to a database conflict.",
            ) from exc

    # --------------------------------------------------
    # REPLACE ROLE PERMISSIONS
    # --------------------------------------------------

    @staticmethod
    async def update_role_permissions(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        permission_ids: list[int],
        current_user_id: int,
    ):

        role = await RoleRepository.get_by_id(
            db,
            role_id,
            organization_id,
        )

        if role is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found.",
            )

        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="System role permissions cannot be modified.",
            )

        if not role.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot modify permissions of an inactive role.",
            )

        permission_ids = list(set(permission_ids))

        permissions = await RoleRepository.get_permissions_by_ids(
            db,
            permission_ids,
        )

        if len(permissions) != len(permission_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more permission IDs are invalid or inactive.",
            )

        # Users may only add permissions they hold themselves. Otherwise
        # anyone with roles.manage could grant themselves everything.
        # Permissions already on the role may stay.
        current_permissions = await RoleRepository.get_role_permissions(
            db,
            role.id,
        )

        added_ids = set(permission_ids) - {
            permission.id for permission in current_permissions
        }

        held_ids = await get_effective_permission_ids(
            db=db,
            user_id=current_user_id,
            organization_id=organization_id,
        )

        if not added_ids <= held_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot grant permissions that you do not have.",
            )

        try:
            await RoleRepository.replace_permissions(
                db,
                role.id,
                permission_ids,
            )

            await db.commit()

            return {
                "message": "Role permissions updated successfully.",
                "role_id": role.id,
                "permission_ids": permission_ids,
            }

        except IntegrityError as exc:
            await db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to update role permissions.",
            ) from exc

    # --------------------------------------------------
    # DEACTIVATE CUSTOM ROLE
    # --------------------------------------------------

    @staticmethod
    async def deactivate_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
    ) -> None:

        role = await RoleRepository.get_by_id(
            db,
            role_id,
            organization_id,
        )

        if role is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found.",
            )

        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="System roles cannot be deactivated.",
            )

        if not role.is_active:
            return

        has_members = await RoleRepository.has_active_members(
            db,
            role.id,
        )

        if has_members:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "This role is assigned to active members. "
                    "Reassign or deactivate those memberships first."
                ),
            )

        role.is_active = False

        await db.commit()

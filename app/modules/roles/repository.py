from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.role import Role
from app.models.permission import Permission
from app.models.role_permission import RolePermission
from app.models.organization_member import OrganizationMember
from app.models.user_role import UserRole


class RoleRepository:

    # --------------------------------------------------
    # ROLE QUERIES
    # --------------------------------------------------

    @staticmethod
    async def get_by_id(
        db: AsyncSession,
        role_id: int,
        organization_id: int,
    ) -> Role | None:

        result = await db.execute(
            select(Role).where(
                Role.id == role_id,
                Role.organization_id == organization_id,
                Role.deleted_at.is_(None),
            )
        )

        return result.scalar_one_or_none()

    @staticmethod
    async def get_global_role(
        db: AsyncSession,
        role_id: int,
    ) -> Role | None:

        result = await db.execute(
            select(Role).where(
                Role.id == role_id,
                Role.organization_id.is_(None),
            )
        )

        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_by_organization(
        db: AsyncSession,
        organization_id: int,
    ) -> list[Role]:

        result = await db.execute(
            select(Role)
            .where(
                Role.organization_id == organization_id,
                Role.deleted_at.is_(None),
            )
            .order_by(Role.name)
        )

        return list(result.scalars().all())

    @staticmethod
    async def get_by_code(
        db: AsyncSession,
        code: str,
        organization_id: int,
    ) -> Role | None:

        result = await db.execute(
            select(Role).where(
                Role.code == code,
                Role.organization_id == organization_id,
            )
        )

        return result.scalar_one_or_none()

    # --------------------------------------------------
    # ROLE CREATION AND UPDATES
    # --------------------------------------------------

    @staticmethod
    async def create(
        db: AsyncSession,
        role: Role,
    ) -> Role:

        db.add(role)
        await db.flush()

        return role

    @staticmethod
    async def save(
        db: AsyncSession,
        role: Role,
    ) -> Role:

        await db.flush()
        await db.refresh(role)

        return role

    # --------------------------------------------------
    # PERMISSION QUERIES
    # --------------------------------------------------

    @staticmethod
    async def get_permissions_by_ids(
        db: AsyncSession,
        permission_ids: list[int],
    ) -> list[Permission]:

        result = await db.execute(
            select(Permission).where(
                Permission.id.in_(permission_ids),
                Permission.is_active.is_(True),
            )
        )

        return list(result.scalars().all())

    @staticmethod
    async def get_role_permissions(
        db: AsyncSession,
        role_id: int,
    ) -> list[Permission]:

        result = await db.execute(
            select(Permission)
            .join(
                RolePermission,
                RolePermission.permission_id == Permission.id,
            )
            .where(
                RolePermission.role_id == role_id,
            )
            .order_by(Permission.code)
        )

        return list(result.scalars().all())

    @staticmethod
    async def replace_permissions(
        db: AsyncSession,
        role_id: int,
        permission_ids: list[int],
    ) -> None:

        await db.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role_id
            )
        )

        for permission_id in permission_ids:
            db.add(
                RolePermission(
                    role_id=role_id,
                    permission_id=permission_id,
                )
            )

        await db.flush()

    # --------------------------------------------------
    # ROLE ASSIGNMENT CHECKS
    # --------------------------------------------------

    @staticmethod
    async def has_active_members(
        db: AsyncSession,
        role_id: int,
    ) -> bool:

        organization_query = select(
            OrganizationMember.id
        ).where(
            OrganizationMember.role_id == role_id,
            OrganizationMember.is_active.is_(True),
        ).limit(1)

        global_query = select(
            UserRole.id
        ).where(
            UserRole.role_id == role_id,
            UserRole.is_active.is_(True),
        ).limit(1)

        organization_result = await db.execute(
            organization_query
        )

        if organization_result.scalar_one_or_none() is not None:
            return True

        global_result = await db.execute(global_query)

        return global_result.scalar_one_or_none() is not None

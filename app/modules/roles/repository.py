from collections.abc import Collection

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.role import Role
from app.models.permission import Module, Permission
from app.models.role_permission import RolePermission
from app.models.organization_member import OrganizationMember
from app.models.user import User
from app.models.user_role import UserRole


class RoleRepository:

    # --------------------------------------------------
    # ORGANIZATION
    # --------------------------------------------------

    @staticmethod
    async def get_organization(
        db: AsyncSession,
        organization_id: int,
        lock: bool = False,
    ) -> Organization | None:
        """
        With lock=True, role changes in one organization run one at a time.

        Uses FOR NO KEY UPDATE, which does not block other transactions
        from inserting rows that reference the organization.
        """

        query = (
            select(Organization)
            .where(
                Organization.id == organization_id,
                Organization.deleted_at.is_(None),
            )
            .execution_options(populate_existing=True)
        )

        if lock:
            query = query.with_for_update(key_share=True)

        return await db.scalar(query)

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
            .execution_options(populate_existing=True)
        )

        return result.scalar_one_or_none()

    @staticmethod
    async def get_global_roles(
        db: AsyncSession,
        lock: bool = False,
    ) -> list[Role]:
        """
        With lock=True, changes to global assignments run one at a time.
        """

        query = (
            select(Role)
            .where(
                Role.organization_id.is_(None),
                Role.deleted_at.is_(None),
            )
            .order_by(Role.id)
            .execution_options(populate_existing=True)
        )

        if lock:
            query = query.with_for_update(key_share=True)

        return list((await db.scalars(query)).all())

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
    # ROLE CREATION
    # --------------------------------------------------

    @staticmethod
    async def create(
        db: AsyncSession,
        role: Role,
    ) -> Role:

        db.add(role)
        await db.flush()

        return role

    # --------------------------------------------------
    # PERMISSION QUERIES
    # --------------------------------------------------

    @staticmethod
    async def get_active_modules(db: AsyncSession) -> list[Module]:

        result = await db.scalars(
            select(Module)
            .where(Module.is_active.is_(True))
            .order_by(Module.code)
        )

        return list(result.all())

    @staticmethod
    async def get_active_permissions(db: AsyncSession) -> list[Permission]:

        result = await db.scalars(
            select(Permission)
            .join(Module, Module.id == Permission.module_id)
            .where(
                Permission.is_active.is_(True),
                Module.is_active.is_(True),
            )
            .order_by(Permission.code)
        )

        return list(result.all())

    @staticmethod
    async def lock_active_permissions(
        db: AsyncSession,
        permission_ids: Collection[int],
    ) -> list[Permission]:
        """
        Get permissions and prevent them and their modules from being
        deactivated until the transaction ends.
        """

        if not permission_ids:
            return []

        result = await db.scalars(
            select(Permission)
            .join(Module, Module.id == Permission.module_id)
            .where(
                Permission.id.in_(permission_ids),
                Permission.is_active.is_(True),
                Module.is_active.is_(True),
            )
            .order_by(Permission.id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )

        return list(result.all())

    @staticmethod
    async def get_role_permissions(
        db: AsyncSession,
        role_id: int,
    ) -> list[Permission]:
        """
        Permissions of the role that currently work.
        """

        result = await db.execute(
            select(Permission)
            .join(
                RolePermission,
                RolePermission.permission_id == Permission.id,
            )
            .join(Module, Module.id == Permission.module_id)
            .where(
                RolePermission.role_id == role_id,
                Permission.is_active.is_(True),
                Module.is_active.is_(True),
            )
            .order_by(Permission.code)
        )

        return list(result.scalars().all())

    @staticmethod
    async def get_mapped_permissions(
        db: AsyncSession,
        role_id: int,
    ) -> dict[int, str]:
        """
        ID and code of every mapping of the role, even inactive ones.
        """

        result = await db.execute(
            select(Permission.id, Permission.code)
            .join(
                RolePermission,
                RolePermission.permission_id == Permission.id,
            )
            .where(RolePermission.role_id == role_id)
        )

        return dict(result.all())

    @staticmethod
    async def change_permissions(
        db: AsyncSession,
        role_id: int,
        added_ids: Collection[int],
        removed_ids: Collection[int],
    ) -> None:

        if removed_ids:
            await db.execute(
                delete(RolePermission).where(
                    RolePermission.role_id == role_id,
                    RolePermission.permission_id.in_(removed_ids),
                )
            )

        if added_ids:
            await db.execute(
                insert(RolePermission),
                [
                    {"role_id": role_id, "permission_id": permission_id}
                    for permission_id in sorted(added_ids)
                ],
            )

    # --------------------------------------------------
    # ORGANIZATION ROLE ASSIGNMENTS
    # --------------------------------------------------

    @staticmethod
    async def has_active_members(
        db: AsyncSession,
        role_id: int,
    ) -> bool:

        member_id = await db.scalar(
            select(OrganizationMember.id)
            .where(
                OrganizationMember.role_id == role_id,
                OrganizationMember.is_active.is_(True),
                OrganizationMember.deleted_at.is_(None),
            )
            .limit(1)
        )

        return member_id is not None

    @staticmethod
    async def get_member(
        db: AsyncSession,
        organization_id: int,
        user_id: int,
    ) -> OrganizationMember | None:

        return await db.scalar(
            select(OrganizationMember)
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.deleted_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    @staticmethod
    async def has_other_active_member(
        db: AsyncSession,
        organization_id: int,
        role_code: str,
        excluded_user_id: int,
    ) -> bool:
        """
        Whether someone else can still act with this role.
        """

        member_id = await db.scalar(
            select(OrganizationMember.id)
            .join(Role, Role.id == OrganizationMember.role_id)
            .join(User, User.id == OrganizationMember.user_id)
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id != excluded_user_id,
                OrganizationMember.is_active.is_(True),
                OrganizationMember.deleted_at.is_(None),
                Role.code == role_code,
                Role.is_active.is_(True),
                Role.deleted_at.is_(None),
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
            .limit(1)
        )

        return member_id is not None

    # --------------------------------------------------
    # GLOBAL ROLE ASSIGNMENTS
    # --------------------------------------------------

    @staticmethod
    async def lock_active_user(
        db: AsyncSession,
        user_id: int,
    ) -> User | None:
        """
        Get a user and prevent them from being deactivated
        until the transaction ends.
        """

        return await db.scalar(
            select(User)
            .where(
                User.id == user_id,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )

    @staticmethod
    async def get_user_roles(
        db: AsyncSession,
        user_id: int,
    ) -> list[tuple[UserRole, Role]]:
        """
        Global role assignments of a user, including inactive ones.
        """

        result = await db.execute(
            select(UserRole, Role)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.user_id == user_id,
                Role.organization_id.is_(None),
                Role.deleted_at.is_(None),
            )
            .order_by(Role.name)
            .execution_options(populate_existing=True)
        )

        return list(result.all())

    @staticmethod
    async def get_user_role(
        db: AsyncSession,
        user_id: int,
        role_id: int,
    ) -> UserRole | None:

        return await db.scalar(
            select(UserRole)
            .where(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    @staticmethod
    async def has_other_active_global_holder(
        db: AsyncSession,
        role_code: str,
        excluded_user_id: int | None = None,
    ) -> bool:

        query = (
            select(UserRole.id)
            .join(Role, Role.id == UserRole.role_id)
            .join(User, User.id == UserRole.user_id)
            .where(
                UserRole.is_active.is_(True),
                Role.code == role_code,
                Role.organization_id.is_(None),
                Role.is_active.is_(True),
                Role.deleted_at.is_(None),
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
            .limit(1)
        )

        if excluded_user_id is not None:
            query = query.where(UserRole.user_id != excluded_user_id)

        return await db.scalar(query) is not None

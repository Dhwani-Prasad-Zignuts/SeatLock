"""
Assigning roles to users.

Organization roles are stored on organization_members, global roles in
user_roles. The two are never mixed.
"""

from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import (
    get_active_role_permission_ids,
    has_global_permission,
)
from app.core.rbac_catalog import (
    ORGANIZATION_OWNER_ROLE,
    PLATFORM_ADMIN_ROLE,
)
from app.models.organization_member import OrganizationMember
from app.models.role import Role
from app.models.user_role import UserRole
from app.modules.audit.service import Actor, record_audit
from app.modules.roles.delegation import deny_escalation, holds_permissions
from app.modules.roles.repository import RoleRepository
from app.modules.roles.service import (
    get_organization_or_404,
    get_role_or_404,
    lock_organization_for_role_change,
)


def _conflict(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=detail,
    )


def _not_found(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail,
    )


@dataclass(frozen=True)
class MemberRole:
    organization_id: int
    user_id: int
    role_id: int
    role_code: str
    role_name: str
    is_active: bool


@dataclass(frozen=True)
class GlobalRoleAssignment:
    user_id: int
    role_id: int
    role_code: str
    role_name: str
    is_active: bool
    assigned_at: datetime


class MemberRoleService:
    """
    Roles of existing organization members.

    Creating and removing memberships belongs to the Organizations module.
    """

    # --------------------------------------------------
    # FOR THE ORGANIZATIONS MODULE (these do not commit)
    # --------------------------------------------------

    @staticmethod
    async def get_role_for_new_member(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
        actor: Actor,
    ) -> Role:
        """
        Check that the actor may give this role to someone, and return it.

        Call it in the transaction that creates the membership. The role
        can't be deactivated until that transaction ends.
        """

        await lock_organization_for_role_change(db, organization_id, actor)

        role = await MemberRoleService._get_assignable_role(
            db,
            organization_id,
            role_id,
        )

        await MemberRoleService._check_delegation(
            db,
            actor,
            organization_id,
            user_id=None,
            roles=[role],
        )

        return role

    @staticmethod
    async def ensure_other_owner(
        db: AsyncSession,
        organization_id: int,
        user_id: int,
    ) -> None:
        """
        Raise 409 if no other active owner would remain without this user.

        Call it before removing or deactivating an owner's membership, in
        the same transaction. It locks the organization, so two owners
        can't be removed at the same time.
        """

        await get_organization_or_404(db, organization_id, lock=True)

        if not await RoleRepository.has_other_active_member(
            db,
            organization_id,
            ORGANIZATION_OWNER_ROLE,
            excluded_user_id=user_id,
        ):
            raise _conflict(
                "The organization must keep at least one active owner."
            )

    # --------------------------------------------------
    # CHECKS
    # --------------------------------------------------

    @staticmethod
    async def _get_assignable_role(
        db: AsyncSession,
        organization_id: int,
        role_id: int,
    ) -> Role:

        # Global roles and roles of other organizations are not found.
        role = await get_role_or_404(db, organization_id, role_id)

        if not role.is_active:
            raise _conflict("This role is inactive.")

        return role

    @staticmethod
    async def _get_member(
        db: AsyncSession,
        organization_id: int,
        user_id: int,
    ) -> OrganizationMember:

        member = await RoleRepository.get_member(
            db,
            organization_id,
            user_id,
        )

        if member is None:
            raise _not_found("Organization member not found.")

        return member

    @staticmethod
    async def _check_delegation(
        db: AsyncSession,
        actor: Actor,
        organization_id: int,
        user_id: int | None,
        roles: list[Role],
    ) -> None:
        """
        The actor must hold everything in the roles they give or take.
        """

        permission_ids = await get_active_role_permission_ids(
            db,
            {role.id for role in roles},
        )

        if not await holds_permissions(
            db,
            actor,
            permission_ids,
            organization_id,
        ):
            await deny_escalation(
                db,
                actor,
                "You cannot manage a role with more permissions than yours.",
                role_id=roles[0].id,
                attempted={
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "roles": [role.code for role in roles],
                },
            )

    @staticmethod
    def _audit(
        db: AsyncSession,
        actor: Actor,
        action: str,
        member: OrganizationMember,
        old_role: Role,
        new_role: Role,
        was_active: bool,
    ) -> None:

        def values(role: Role, is_active: bool) -> dict:
            return {
                "organization_id": member.organization_id,
                "user_id": member.user_id,
                "role_id": role.id,
                "role_code": role.code,
                "is_active": is_active,
            }

        record_audit(
            db,
            actor,
            action=action,
            entity_type="organization_member",
            entity_id=member.id,
            old_values=values(old_role, was_active),
            new_values=values(new_role, member.is_active),
        )

    @staticmethod
    def _result(member: OrganizationMember, role: Role) -> MemberRole:
        return MemberRole(
            organization_id=member.organization_id,
            user_id=member.user_id,
            role_id=role.id,
            role_code=role.code,
            role_name=role.name,
            is_active=member.is_active,
        )

    # --------------------------------------------------
    # OPERATIONS
    # --------------------------------------------------

    @staticmethod
    async def assign_role(
        db: AsyncSession,
        organization_id: int,
        user_id: int,
        role_id: int,
        actor: Actor,
    ) -> MemberRole:
        """
        Give a role to a member whose assignment was deactivated.
        """

        await lock_organization_for_role_change(db, organization_id, actor)

        member = await MemberRoleService._get_member(
            db, organization_id, user_id
        )

        if member.is_active:
            raise _conflict("This member already has an active role.")

        if await RoleRepository.lock_active_user(db, user_id) is None:
            raise _conflict("This user account is inactive.")

        role = await MemberRoleService._get_assignable_role(
            db, organization_id, role_id
        )

        await MemberRoleService._check_delegation(
            db, actor, organization_id, user_id, [role]
        )

        old_role = await db.get_one(Role, member.role_id)

        member.role_id = role.id
        member.is_active = True
        member.updated_by = actor.user_id

        MemberRoleService._audit(
            db,
            actor,
            "member_role.assigned",
            member,
            old_role=old_role,
            new_role=role,
            was_active=False,
        )

        await db.commit()

        return MemberRoleService._result(member, role)

    @staticmethod
    async def change_role(
        db: AsyncSession,
        organization_id: int,
        user_id: int,
        role_id: int,
        actor: Actor,
    ) -> MemberRole:

        await lock_organization_for_role_change(db, organization_id, actor)

        member = await MemberRoleService._get_member(
            db, organization_id, user_id
        )

        if not member.is_active:
            raise _conflict("This member has no active role to change.")

        role = await MemberRoleService._get_assignable_role(
            db, organization_id, role_id
        )

        old_role = await db.get_one(Role, member.role_id)

        await MemberRoleService._check_delegation(
            db, actor, organization_id, user_id, [role, old_role]
        )

        if role.id == old_role.id:
            return MemberRoleService._result(member, role)

        if old_role.code == ORGANIZATION_OWNER_ROLE:
            await MemberRoleService.ensure_other_owner(
                db, organization_id, user_id
            )

        member.role_id = role.id
        member.updated_by = actor.user_id

        MemberRoleService._audit(
            db,
            actor,
            "member_role.changed",
            member,
            old_role=old_role,
            new_role=role,
            was_active=True,
        )

        await db.commit()

        return MemberRoleService._result(member, role)

    @staticmethod
    async def deactivate_role(
        db: AsyncSession,
        organization_id: int,
        user_id: int,
        actor: Actor,
    ) -> None:
        """
        Remove a member's access. The membership row is kept.
        """

        await lock_organization_for_role_change(db, organization_id, actor)

        member = await MemberRoleService._get_member(
            db, organization_id, user_id
        )

        if not member.is_active:
            return

        role = await db.get_one(Role, member.role_id)

        await MemberRoleService._check_delegation(
            db, actor, organization_id, user_id, [role]
        )

        if role.code == ORGANIZATION_OWNER_ROLE:
            await MemberRoleService.ensure_other_owner(
                db, organization_id, user_id
            )

        member.is_active = False
        member.updated_by = actor.user_id

        MemberRoleService._audit(
            db,
            actor,
            "member_role.deactivated",
            member,
            old_role=role,
            new_role=role,
            was_active=True,
        )

        await db.commit()


class GlobalRoleService:

    # --------------------------------------------------
    # READ
    # --------------------------------------------------

    @staticmethod
    async def list_roles(db: AsyncSession) -> list[Role]:
        return await RoleRepository.get_global_roles(db)

    @staticmethod
    async def list_assignments(
        db: AsyncSession,
        user_id: int,
    ) -> list[GlobalRoleAssignment]:

        return [
            GlobalRoleService._result(assignment, role)
            for assignment, role in await RoleRepository.get_user_roles(
                db, user_id
            )
        ]

    # --------------------------------------------------
    # CHECKS
    # --------------------------------------------------

    @staticmethod
    async def _lock_roles(
        db: AsyncSession,
        actor: Actor,
    ) -> dict[int, Role]:
        """
        Start a global assignment change.

        Locks all global roles (there are only a few), so these changes
        run one at a time.
        """

        roles = await RoleRepository.get_global_roles(db, lock=True)

        # The actor may have lost their role while waiting for the lock.
        if not await has_global_permission(
            db, actor.user_id, "roles.manage"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have the required global permission.",
            )

        return {role.id: role for role in roles}

    @staticmethod
    def _get_role(roles: dict[int, Role], role_id: int) -> Role:

        role = roles.get(role_id)

        if role is None:
            raise _not_found("Global role not found.")

        return role

    @staticmethod
    async def _get_active_assignment(
        db: AsyncSession,
        user_id: int,
        role_id: int,
    ) -> UserRole:

        assignment = await RoleRepository.get_user_role(db, user_id, role_id)

        if assignment is None or not assignment.is_active:
            raise _not_found("The user does not have this role.")

        return assignment

    @staticmethod
    async def _check_delegation(
        db: AsyncSession,
        actor: Actor,
        user_id: int,
        roles: list[Role],
    ) -> None:

        permission_ids = await get_active_role_permission_ids(
            db,
            {role.id for role in roles},
        )

        if not await holds_permissions(
            db,
            actor,
            permission_ids,
            organization_id=None,
        ):
            await deny_escalation(
                db,
                actor,
                "You cannot manage a role with more permissions than yours.",
                role_id=roles[0].id,
                attempted={
                    "user_id": user_id,
                    "roles": [role.code for role in roles],
                },
            )

    @staticmethod
    async def _ensure_other_admin(
        db: AsyncSession,
        user_id: int,
        role: Role,
    ) -> None:

        if role.code != PLATFORM_ADMIN_ROLE:
            return

        if not await RoleRepository.has_other_active_global_holder(
            db,
            PLATFORM_ADMIN_ROLE,
            excluded_user_id=user_id,
        ):
            raise _conflict(
                "The platform must keep at least one active administrator."
            )

    @staticmethod
    async def _activate(
        db: AsyncSession,
        user_id: int,
        role: Role,
        actor: Actor,
    ) -> UserRole:
        """
        Create the assignment, or reactivate an old one.
        """

        if not role.is_active:
            raise _conflict("This role is inactive.")

        if await RoleRepository.lock_active_user(db, user_id) is None:
            raise _not_found("Active user not found.")

        assignment = await RoleRepository.get_user_role(db, user_id, role.id)

        if assignment is None:
            assignment = UserRole(
                user_id=user_id,
                role_id=role.id,
                is_active=True,
                created_by=actor.user_id,
            )
            db.add(assignment)

        elif assignment.is_active:
            raise _conflict("The user already has this role.")

        else:
            assignment.is_active = True
            assignment.assigned_at = func.now()
            assignment.updated_by = actor.user_id

        await db.flush()
        await db.refresh(assignment)

        return assignment

    @staticmethod
    def _values(
        user_id: int,
        role: Role,
        is_active: bool,
    ) -> dict:
        return {
            "user_id": user_id,
            "role_id": role.id,
            "role_code": role.code,
            "is_active": is_active,
        }

    @staticmethod
    def _result(assignment: UserRole, role: Role) -> GlobalRoleAssignment:
        return GlobalRoleAssignment(
            user_id=assignment.user_id,
            role_id=role.id,
            role_code=role.code,
            role_name=role.name,
            is_active=assignment.is_active,
            assigned_at=assignment.assigned_at,
        )

    # --------------------------------------------------
    # OPERATIONS
    # --------------------------------------------------

    @staticmethod
    async def assign_role(
        db: AsyncSession,
        user_id: int,
        role_id: int,
        actor: Actor,
    ) -> GlobalRoleAssignment:

        roles = await GlobalRoleService._lock_roles(db, actor)
        role = GlobalRoleService._get_role(roles, role_id)

        await GlobalRoleService._check_delegation(db, actor, user_id, [role])

        return await GlobalRoleService._assign_and_commit(
            db, user_id, role, actor
        )

    @staticmethod
    async def _assign_and_commit(
        db: AsyncSession,
        user_id: int,
        role: Role,
        actor: Actor,
    ) -> GlobalRoleAssignment:

        assignment = await GlobalRoleService._activate(
            db, user_id, role, actor
        )

        record_audit(
            db,
            actor,
            action="global_role.assigned",
            entity_type="user_role",
            entity_id=assignment.id,
            new_values=GlobalRoleService._values(user_id, role, True),
        )

        await db.commit()

        return GlobalRoleService._result(assignment, role)

    @staticmethod
    async def change_role(
        db: AsyncSession,
        user_id: int,
        role_id: int,
        new_role_id: int,
        actor: Actor,
    ) -> GlobalRoleAssignment:
        """
        Replace one global role of a user with another.

        The old assignment is kept as inactive.
        """

        roles = await GlobalRoleService._lock_roles(db, actor)
        old_role = GlobalRoleService._get_role(roles, role_id)
        new_role = GlobalRoleService._get_role(roles, new_role_id)

        old_assignment = await GlobalRoleService._get_active_assignment(
            db, user_id, old_role.id
        )

        await GlobalRoleService._check_delegation(
            db, actor, user_id, [new_role, old_role]
        )

        if new_role.id == old_role.id:
            return GlobalRoleService._result(old_assignment, old_role)

        await GlobalRoleService._ensure_other_admin(db, user_id, old_role)

        new_assignment = await GlobalRoleService._activate(
            db, user_id, new_role, actor
        )

        old_assignment.is_active = False
        old_assignment.updated_by = actor.user_id

        record_audit(
            db,
            actor,
            action="global_role.changed",
            entity_type="user_role",
            entity_id=new_assignment.id,
            old_values=GlobalRoleService._values(user_id, old_role, True),
            new_values=GlobalRoleService._values(user_id, new_role, True),
        )

        await db.commit()

        return GlobalRoleService._result(new_assignment, new_role)

    @staticmethod
    async def deactivate_role(
        db: AsyncSession,
        user_id: int,
        role_id: int,
        actor: Actor,
    ) -> None:

        roles = await GlobalRoleService._lock_roles(db, actor)
        role = GlobalRoleService._get_role(roles, role_id)

        assignment = await GlobalRoleService._get_active_assignment(
            db, user_id, role.id
        )

        await GlobalRoleService._check_delegation(db, actor, user_id, [role])
        await GlobalRoleService._ensure_other_admin(db, user_id, role)

        assignment.is_active = False
        assignment.updated_by = actor.user_id

        record_audit(
            db,
            actor,
            action="global_role.deactivated",
            entity_type="user_role",
            entity_id=assignment.id,
            old_values=GlobalRoleService._values(user_id, role, True),
            new_values=GlobalRoleService._values(user_id, role, False),
        )

        await db.commit()

    # --------------------------------------------------
    # FIRST ADMINISTRATOR
    # --------------------------------------------------

    @staticmethod
    async def bootstrap_platform_admin(
        db: AsyncSession,
        user_id: int,
    ) -> GlobalRoleAssignment:
        """
        Appoint the first platform admin. Only for the command line script.

        Refuses to run once an active platform admin exists, because then
        the API, with its permission checks, must be used.
        """

        roles = await RoleRepository.get_global_roles(db, lock=True)

        role = next(
            (r for r in roles if r.code == PLATFORM_ADMIN_ROLE),
            None,
        )

        if role is None:
            raise _not_found("Platform admin role not found. Seed it first.")

        if await RoleRepository.has_other_active_global_holder(
            db, PLATFORM_ADMIN_ROLE
        ):
            raise _conflict("An active platform administrator already exists.")

        return await GlobalRoleService._assign_and_commit(
            db, user_id, role, Actor(user_id=None)
        )

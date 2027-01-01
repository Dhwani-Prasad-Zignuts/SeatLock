"""
Creating the permission catalog and the default roles.

Everything here can run repeatedly and in parallel without creating
duplicates. Nothing here commits: the caller controls the transaction.
"""

from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac_catalog import (
    GLOBAL_ROLES,
    MODULES,
    ORGANIZATION_ROLES,
    PERMISSIONS,
    RoleDefinition,
)
from app.models.permission import Module, Permission
from app.models.role import Role
from app.models.role_permission import RolePermission


async def provision_permission_catalog(db: AsyncSession) -> None:
    """
    Create missing modules and permissions. Existing ones, including
    deactivated ones, are left unchanged.
    """

    await db.execute(
        insert(Module)
        .values([
            {"code": code, "name": name}
            for code, name in MODULES.items()
        ])
        .on_conflict_do_nothing(index_elements=[Module.code])
    )

    module_ids = dict(
        (await db.execute(select(Module.code, Module.id))).all()
    )

    await db.execute(
        insert(Permission)
        .values([
            {
                "module_id": module_ids[module_code],
                "code": definition.code,
                "name": definition.description,
                "description": definition.description,
            }
            for module_code, definitions in PERMISSIONS.items()
            for definition in definitions
        ])
        .on_conflict_do_nothing(index_elements=[Permission.code])
    )


async def provision_global_roles(db: AsyncSession) -> dict[str, Role]:

    return await _provision_roles(db, GLOBAL_ROLES, organization_id=None)


async def provision_organization_roles(
    db: AsyncSession,
    organization_id: int,
) -> dict[str, Role]:
    """
    Create the default roles of an organization and return them by code.

    The Organizations module calls this after inserting (and flushing)
    a new organization, in the same transaction.
    """

    return await _provision_roles(db, ORGANIZATION_ROLES, organization_id)


async def _provision_roles(
    db: AsyncSession,
    definitions: Mapping[str, RoleDefinition],
    organization_id: int | None,
) -> dict[str, Role]:

    await db.execute(
        insert(Role)
        .values([
            {
                "organization_id": organization_id,
                "code": code,
                "name": definition.name,
                "description": definition.description,
                "is_system": True,
            }
            for code, definition in definitions.items()
        ])
        .on_conflict_do_nothing()
    )

    result = await db.scalars(
        select(Role).where(
            Role.organization_id == organization_id,
            Role.code.in_(definitions),
        )
    )

    roles = {role.code: role for role in result}

    for role in roles.values():
        if not role.is_system:
            raise ValueError(
                f"Role code {role.code!r} is used by a custom role "
                f"(role ID {role.id})."
            )

    permission_ids = dict(
        (await db.execute(select(Permission.code, Permission.id)))
        .all()
    )

    missing = {
        code
        for definition in definitions.values()
        for code in definition.permissions
    } - permission_ids.keys()

    if missing:
        raise ValueError(
            f"Permissions not found: {', '.join(sorted(missing))}. "
            "Run scripts.seed_rbac first."
        )

    # Inactive permissions are mapped too. They don't work while
    # inactive, and work again for every organization once reactivated.
    await db.execute(
        insert(RolePermission)
        .values([
            {
                "role_id": roles[role_code].id,
                "permission_id": permission_ids[permission_code],
            }
            for role_code, definition in definitions.items()
            for permission_code in definition.permissions
        ])
        .on_conflict_do_nothing(constraint="uq_role_permission")
    )

    return roles

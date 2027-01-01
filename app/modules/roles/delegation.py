"""
Rules against privilege escalation, shared by the role services.
"""

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import (
    get_effective_permission_ids,
    get_global_permission_ids,
    is_platform_admin,
)
from app.modules.audit.service import Actor, record_audit


async def deny_escalation(
    db: AsyncSession,
    actor: Actor,
    detail: str,
    role_id: int,
    attempted: dict,
) -> None:
    """
    Record a privilege escalation attempt and raise 403.

    Commits, so it must be called before anything is changed.
    """

    record_audit(
        db,
        actor,
        action="rbac.escalation_denied",
        entity_type="role",
        entity_id=role_id,
        new_values={**attempted, "reason": detail},
    )
    await db.commit()

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=detail,
    )


async def holds_permissions(
    db: AsyncSession,
    actor: Actor,
    permission_ids: set[int],
    organization_id: int | None,
) -> bool:
    """
    Whether the actor may hand out, or take away, these permissions.

    Users can only delegate what they hold themselves. Otherwise anyone
    with roles.manage could give themselves everything. Platform admins
    are exempt: they can already appoint any administrator.

    organization_id is None for global roles.
    """

    if await is_platform_admin(db, actor.user_id):
        return True

    if organization_id is None:
        held_ids = await get_global_permission_ids(db, actor.user_id)
    else:
        held_ids = await get_effective_permission_ids(
            db=db,
            user_id=actor.user_id,
            organization_id=organization_id,
        )

    return permission_ids <= held_ids

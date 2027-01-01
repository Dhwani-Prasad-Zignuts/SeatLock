from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import (
    require_global_permission,
    require_permission,
)
from app.models.user import User
from app.modules.audit.service import Actor
from app.modules.roles.assignment_service import (
    GlobalRoleService,
    MemberRoleService,
)
from app.modules.roles.schemas import (
    GlobalRoleAssignmentResponse,
    MemberRoleResponse,
    RoleAssignmentRequest,
    RoleResponse,
)
from app.shared.validators import DbId


member_router = APIRouter(
    prefix="/organizations/{organization_id}/members/{user_id}/role",
    tags=["Organization Role Assignments"],
)

admin_router = APIRouter(
    prefix="/admin",
    tags=["Global Role Assignments"],
)


# --------------------------------------------------
# ORGANIZATION MEMBERS
# --------------------------------------------------

@member_router.post(
    "",
    response_model=MemberRoleResponse,
)
async def assign_member_role(
    organization_id: DbId,
    user_id: DbId,
    payload: RoleAssignmentRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    """
    Assign a role to an existing member who has no active role.

    This restores the member's access. It does not create memberships.
    """

    return await MemberRoleService.assign_role(
        db=db,
        organization_id=organization_id,
        user_id=user_id,
        role_id=payload.role_id,
        actor=Actor.from_request(current_user.id, request),
    )


@member_router.patch(
    "",
    response_model=MemberRoleResponse,
)
async def change_member_role(
    organization_id: DbId,
    user_id: DbId,
    payload: RoleAssignmentRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    """Change the role of an active member."""

    return await MemberRoleService.change_role(
        db=db,
        organization_id=organization_id,
        user_id=user_id,
        role_id=payload.role_id,
        actor=Actor.from_request(current_user.id, request),
    )


@member_router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def deactivate_member_role(
    organization_id: DbId,
    user_id: DbId,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    """
    Deactivate a member's role. They lose access to the organization,
    but the membership record is kept.
    """

    await MemberRoleService.deactivate_role(
        db=db,
        organization_id=organization_id,
        user_id=user_id,
        actor=Actor.from_request(current_user.id, request),
    )


# --------------------------------------------------
# GLOBAL ROLES
# --------------------------------------------------

@admin_router.get(
    "/roles",
    response_model=list[RoleResponse],
)
async def list_global_roles(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_global_permission("roles.view")
    ),
):
    return await GlobalRoleService.list_roles(db)


@admin_router.get(
    "/users/{user_id}/roles",
    response_model=list[GlobalRoleAssignmentResponse],
)
async def list_user_global_roles(
    user_id: DbId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_global_permission("roles.view")
    ),
):
    """Global roles of a user, including deactivated assignments."""

    return await GlobalRoleService.list_assignments(db, user_id)


@admin_router.post(
    "/users/{user_id}/roles",
    response_model=GlobalRoleAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def assign_global_role(
    user_id: DbId,
    payload: RoleAssignmentRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_global_permission("roles.manage")
    ),
):
    return await GlobalRoleService.assign_role(
        db=db,
        user_id=user_id,
        role_id=payload.role_id,
        actor=Actor.from_request(current_user.id, request),
    )


@admin_router.patch(
    "/users/{user_id}/roles/{role_id}",
    response_model=GlobalRoleAssignmentResponse,
)
async def change_global_role(
    user_id: DbId,
    role_id: DbId,
    payload: RoleAssignmentRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_global_permission("roles.manage")
    ),
):
    """Replace the global role in the path with the one in the body."""

    return await GlobalRoleService.change_role(
        db=db,
        user_id=user_id,
        role_id=role_id,
        new_role_id=payload.role_id,
        actor=Actor.from_request(current_user.id, request),
    )


@admin_router.delete(
    "/users/{user_id}/roles/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def deactivate_global_role(
    user_id: DbId,
    role_id: DbId,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_global_permission("roles.manage")
    ),
):
    await GlobalRoleService.deactivate_role(
        db=db,
        user_id=user_id,
        role_id=role_id,
        actor=Actor.from_request(current_user.id, request),
    )

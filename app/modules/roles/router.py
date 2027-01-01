from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import (
    get_current_user,
    require_permission,
)

from app.models.user import User

from app.modules.roles.schemas import (
    RoleCreate,
    RoleUpdate,
    RoleResponse,
    RoleDetailResponse,
    RolePermissionUpdate,
)

from app.modules.roles.service import RoleService
from app.shared.validators import DbId


router = APIRouter(
    prefix="/organizations/{organization_id}/roles",
    tags=["Role Management"],
)


# --------------------------------------------------
# LIST ORGANIZATION ROLES
# --------------------------------------------------

@router.get(
    "",
    response_model=list[RoleResponse],
)
async def list_roles(
    organization_id: DbId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.view")
    ),
):
    return await RoleService.list_roles(
        db=db,
        organization_id=organization_id,
    )


# --------------------------------------------------
# GET ROLE DETAILS
# --------------------------------------------------

@router.get(
    "/{role_id}",
    response_model=RoleDetailResponse,
)
async def get_role(
    organization_id: DbId,
    role_id: DbId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.view")
    ),
):
    return await RoleService.get_role(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
    )


# --------------------------------------------------
# CREATE CUSTOM ROLE
# --------------------------------------------------

@router.post(
    "",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_role(
    organization_id: DbId,
    payload: RoleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    return await RoleService.create_role(
        db=db,
        organization_id=organization_id,
        name=payload.name,
        code=payload.code,
        description=payload.description,
    )


# --------------------------------------------------
# UPDATE CUSTOM ROLE
# --------------------------------------------------

@router.patch(
    "/{role_id}",
    response_model=RoleResponse,
)
async def update_role(
    organization_id: DbId,
    role_id: DbId,
    payload: RoleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    return await RoleService.update_role(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
        name=payload.name,
        description=payload.description,
        is_active=payload.is_active,
    )


# --------------------------------------------------
# REPLACE ROLE PERMISSIONS
# --------------------------------------------------

@router.put(
    "/{role_id}/permissions",
)
async def update_role_permissions(
    organization_id: DbId,
    role_id: DbId,
    payload: RolePermissionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    return await RoleService.update_role_permissions(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
        permission_ids=payload.permission_ids,
        current_user_id=current_user.id,
    )


# --------------------------------------------------
# DEACTIVATE CUSTOM ROLE
# --------------------------------------------------

@router.delete(
    "/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def deactivate_role(
    organization_id: DbId,
    role_id: DbId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    await RoleService.deactivate_role(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
    )

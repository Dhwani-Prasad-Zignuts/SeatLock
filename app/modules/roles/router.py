from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import (
    get_current_user,
    require_permission,
)

from app.models.user import User

from app.modules.audit.service import Actor
from app.modules.roles.schemas import (
    CatalogPermissionResponse,
    ModuleResponse,
    PermissionResponse,
    RoleCreate,
    RoleUpdate,
    RoleResponse,
    RoleDetailResponse,
    RolePermissionUpdate,
    RolePermissionUpdateResponse,
)

from app.modules.roles.service import RoleService
from app.shared.validators import DbId


router = APIRouter(
    prefix="/organizations/{organization_id}/roles",
    tags=["Role Management"],
)

catalog_router = APIRouter(tags=["Permission Catalog"])


# --------------------------------------------------
# PERMISSION CATALOG
# --------------------------------------------------

@catalog_router.get(
    "/modules",
    response_model=list[ModuleResponse],
)
async def list_modules(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Active modules. Available to every logged-in user."""

    return await RoleService.list_modules(db)


@catalog_router.get(
    "/permissions",
    response_model=list[CatalogPermissionResponse],
)
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Active permissions of active modules. Available to every logged-in user.

    Only permissions with `is_assignable` can be added to custom roles.
    """

    return await RoleService.list_permissions(db)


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
    request: Request,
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
        actor=Actor.from_request(current_user.id, request),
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
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    return await RoleService.update_role(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
        changes=payload.model_dump(exclude_unset=True),
        actor=Actor.from_request(current_user.id, request),
    )


# --------------------------------------------------
# ROLE PERMISSIONS
# --------------------------------------------------

@router.get(
    "/{role_id}/permissions",
    response_model=list[PermissionResponse],
)
async def get_role_permissions(
    organization_id: DbId,
    role_id: DbId,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.view")
    ),
):
    return await RoleService.get_role_permissions(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
    )


@router.put(
    "/{role_id}/permissions",
    response_model=RolePermissionUpdateResponse,
)
async def update_role_permissions(
    organization_id: DbId,
    role_id: DbId,
    payload: RolePermissionUpdate,
    request: Request,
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
        actor=Actor.from_request(current_user.id, request),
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
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_permission("roles.manage")
    ),
):
    await RoleService.deactivate_role(
        db=db,
        organization_id=organization_id,
        role_id=role_id,
        actor=Actor.from_request(current_user.id, request),
    )

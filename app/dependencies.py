import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.core.jwt import decode_token

from fastapi import Request

from app.core.permissions import (
    has_permission,
    has_global_permission,
)
from app.core.rbac_catalog import (
    CROSS_ORGANIZATION_PERMISSION_CODES,
    ORGANIZATION_PERMISSION_CODES,
    PERMISSION_POLICY,
)
from app.shared.validators import MAX_DB_ID

# Login takes JSON, so Swagger's Authorize dialog asks for the access token.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return credentials.credentials


async def get_current_user(
    token: str = Depends(get_bearer_token),
    db: AsyncSession = Depends(get_db)
) -> User:

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = decode_token(token)

        if payload.get("type") != "access":
            raise credentials_exception

        user_id = int(payload.get("sub"))
        family_id = uuid.UUID(str(payload.get("sid")))

    except (ValueError, TypeError):
        raise credentials_exception

    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),

            # The login session must not have been logged out or revoked.
            exists().where(
                AuthSession.user_id == User.id,
                AuthSession.family_id == family_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > func.now(),
            ),
        )
    )

    user = result.scalar_one_or_none()

    if not user:
        raise credentials_exception

    return user

def get_requested_organization_id(request: Request) -> str | None:
    """
    Read the organization ID from the URL path, else from the query.
    """

    path_id = (
        request.path_params.get("organization_id")
        or request.path_params.get("org_id")
    )

    if path_id is not None:
        return path_id

    query_ids = {
        *request.query_params.getlist("organization_id"),
        *request.query_params.getlist("org_id"),
    }

    # With several values, the endpoint might use a different one
    # than the one checked here.
    if len(query_ids) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Conflicting organization IDs.",
        )

    return next(iter(query_ids), None)


def require_permission(permission_code: str):
    """
    Require a permission for an organization.

    The organization ID is read from the URL path
    or query parameters.

    This only proves access to that organization. An endpoint that loads
    a record by its own ID must also call authorize_resource().
    """

    # Fail at startup instead of denying every request.
    if permission_code not in (
        ORGANIZATION_PERMISSION_CODES | CROSS_ORGANIZATION_PERMISSION_CODES
    ):
        raise ValueError(
            f"Not an organization permission: {permission_code}"
        )

    async def permission_dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:

        organization_id = get_requested_organization_id(request)

        if organization_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization ID is required for this permission.",
            )

        try:
            organization_id = int(organization_id)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid organization ID.",
            )

        if not 1 <= organization_id <= MAX_DB_ID:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid organization ID.",
            )

        allowed = await has_permission(
            db=db,
            user_id=current_user.id,
            organization_id=organization_id,
            permission_code=permission_code,
        )

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )

        return current_user

    return permission_dependency


def require_global_permission(permission_code: str):
    """
    Require a permission through an active global role.
    """

    if permission_code not in PERMISSION_POLICY:
        raise ValueError(f"Unknown permission: {permission_code}")

    async def permission_dependency(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:

        allowed = await has_global_permission(
            db=db,
            user_id=current_user.id,
            permission_code=permission_code,
        )

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have the required global permission.",
            )

        return current_user

    return permission_dependency

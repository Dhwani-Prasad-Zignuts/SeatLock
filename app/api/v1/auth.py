from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user

from app.models.user import User

from app.modules.auth.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshRequest,
    LogoutRequest,
    TokenResponse,
    UserResponse,
)

from app.modules.auth.service import AuthService

from app.core.rate_limiter import check_login_rate_limit

from app.modules.auth.audit import record_auth_event


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


# Length of the user_agent columns in auth_sessions and
# auth_security_events.
USER_AGENT_MAX_LENGTH = 512


def get_request_ip(request: Request) -> str | None:

    # Use the direct peer address unless you have configured
    # trusted reverse-proxy handling.
    return (
        request.client.host
        if request.client
        else None
    )


def get_user_agent(request: Request) -> str | None:

    user_agent = request.headers.get("user-agent")

    # Clients control this header, so fit it to the database column.
    return user_agent[:USER_AGENT_MAX_LENGTH] if user_agent else None


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
async def register(
    data: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):

    try:
        user = await AuthService.register(
            db=db,
            data=data,
            ip_address=get_request_ip(request),
            user_agent=get_user_agent(request),
        )

        return user

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error)
        )


@router.post(
    "/login",
    response_model=TokenResponse
)
async def login(
    data: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):

    redis: Redis = request.app.state.redis

    try:
        await check_login_rate_limit(
            redis=redis,
            email=data.email,
            ip_address=get_request_ip(request) or "unknown",
        )

    except HTTPException as error:

        if error.status_code == 429:

            await record_auth_event(
                db=db,
                event_type="LOGIN_RATE_LIMITED",
                email=data.email,
                ip_address=get_request_ip(request),
                user_agent=get_user_agent(request),
                details={"reason": "rate_limit_exceeded"}
            )

            await db.commit()

        raise

    try:
        return await AuthService.login(
            db=db,
            email=data.email,
            password=data.password,
            ip_address=get_request_ip(request),
            user_agent=get_user_agent(request),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error)
        )


@router.post(
    "/refresh",
    response_model=TokenResponse
)
async def refresh_token(
    data: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):

    try:
        return await AuthService.refresh(
            db=db,
            raw_refresh_token=data.refresh_token,
            ip_address=get_request_ip(request),
            user_agent=get_user_agent(request),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error)
        )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT
)
async def logout(
    data: LogoutRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):

    await AuthService.logout(
        db=db,
        raw_refresh_token=data.refresh_token,
        ip_address=get_request_ip(request),
        user_agent=get_user_agent(request),
    )

    return None


@router.get(
    "/me",
    response_model=UserResponse
)
async def get_my_profile(
    current_user: User = Depends(get_current_user)
):

    return current_user

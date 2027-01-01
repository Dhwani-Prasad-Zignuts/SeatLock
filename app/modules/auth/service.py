# Implement refresh rotation, revocation, and registration race handling

import uuid

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

from app.models.user import User
from app.models.auth_session import AuthSession

from app.core.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    verify_password,
)

from app.core.jwt import (
    create_access_token,
    create_refresh_token,
    hash_refresh_token,
)

from app.modules.auth.audit import record_auth_event

from app.modules.auth.schemas import (
    RegisterRequest,
    TokenResponse,
)


def utc_now():
    return datetime.now(timezone.utc)


def refresh_expiry():
    return utc_now() + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )


async def get_locked_session(
    db: AsyncSession,
    token_hash: str,
) -> AuthSession | None:
    """
    Find a session by token hash and lock its whole family.

    The oldest session of the family acts as the lock. Refreshes and
    logouts of one login therefore run one at a time, even when they
    use different tokens of that login.
    """

    family_id = await db.scalar(
        select(AuthSession.family_id)
        .where(AuthSession.token_hash == token_hash)
    )

    if family_id is None:
        return None

    await db.execute(
        select(AuthSession.id)
        .where(AuthSession.family_id == family_id)
        .order_by(AuthSession.id)
        .limit(1)
        .with_for_update()
    )

    # Read the session only after the lock is held.
    return await db.scalar(
        select(AuthSession)
        .where(AuthSession.token_hash == token_hash)
        .execution_options(populate_existing=True)
    )


async def is_within_reuse_grace(
    db: AsyncSession,
    session: AuthSession,
) -> bool:
    """
    Whether a revoked token was rotated moments ago
    and its login is still active.
    """

    if session.revocation_reason != "rotated":
        return False

    grace = timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS)

    if utc_now() - session.revoked_at >= grace:
        return False

    active_session_id = await db.scalar(
        select(AuthSession.id)
        .where(
            AuthSession.family_id == session.family_id,
            AuthSession.revoked_at.is_(None),
        )
        .limit(1)
    )

    return active_session_id is not None


class AuthService:

    @staticmethod
    async def register(
        db: AsyncSession,
        data: RegisterRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> User:

        new_user = User(
            name=data.name.strip(),
            email=data.email.lower(),
            password_hash=hash_password(data.password),
            is_active=True
        )

        db.add(new_user)

        try:
            # Flush sends INSERT to PostgreSQL but doesn't commit yet.
            await db.flush()

            await record_auth_event(
                db=db,
                event_type="USER_REGISTERED",
                user_id=new_user.id,
                email=new_user.email,
                ip_address=ip_address,
                user_agent=user_agent,
            )

            await db.commit()
            await db.refresh(new_user)

            return new_user

        except IntegrityError as error:
            await db.rollback()

            # The database unique constraint is the final protection
            # against two simultaneous registrations using one email.
            raise ValueError(
                "Email is already registered"
            ) from error

        except Exception:
            await db.rollback()
            raise

    @staticmethod
    async def login(
        db: AsyncSession,
        email: str,
        password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:

        result = await db.execute(
            select(User).where(
                User.email == email.lower(),
                User.deleted_at.is_(None),
            )
        )

        user = result.scalar_one_or_none()

        # Always verify a hash, so timing doesn't reveal unknown emails.
        password_is_valid = verify_password(
            password,
            user.password_hash if user else DUMMY_PASSWORD_HASH
        )

        if not user or not password_is_valid:

            await record_auth_event(
                db=db,
                event_type="LOGIN_FAILED",
                user_id=user.id if user else None,
                email=email.lower(),
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "invalid_credentials"}
            )

            await db.commit()

            raise ValueError("Invalid email or password")

        if not user.is_active:

            await record_auth_event(
                db=db,
                event_type="LOGIN_FAILED",
                user_id=user.id,
                email=user.email,
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "inactive_account"}
            )

            await db.commit()

            raise ValueError("Your account is inactive")

        raw_refresh_token = create_refresh_token()

        session = AuthSession(
            user_id=user.id,
            family_id=uuid.uuid4(),
            token_hash=hash_refresh_token(raw_refresh_token),
            expires_at=refresh_expiry(),
            ip_address=ip_address,
            user_agent=user_agent,
        )

        db.add(session)

        await record_auth_event(
            db=db,
            event_type="LOGIN_SUCCESS",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        try:
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return TokenResponse(
            access_token=create_access_token(user.id, session.family_id),
            refresh_token=raw_refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    @staticmethod
    async def refresh(
        db: AsyncSession,
        raw_refresh_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:

        token_hash = hash_refresh_token(raw_refresh_token)

        old_session = await get_locked_session(db, token_hash)

        if not old_session:
            raise ValueError("Invalid refresh token")

        already_rotated = old_session.revoked_at is not None

        # A previously rotated token is being reused.
        if already_rotated and not await is_within_reuse_grace(
            db,
            old_session
        ):

            await db.execute(
                update(AuthSession)
                .where(
                    AuthSession.family_id == old_session.family_id,
                    AuthSession.revoked_at.is_(None)
                )
                .values(
                    revoked_at=utc_now(),
                    revocation_reason="token_reuse_detected"
                )
            )

            await record_auth_event(
                db=db,
                event_type="REFRESH_REUSE_DETECTED",
                user_id=old_session.user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={"family_id": str(old_session.family_id)}
            )

            await db.commit()

            raise ValueError(
                "Refresh token reuse detected. Please log in again."
            )

        if old_session.expires_at <= utc_now():

            old_session.revoked_at = utc_now()
            old_session.revocation_reason = "expired"

            await db.commit()

            raise ValueError("Refresh token expired")

        # Ensure that the account is still active.
        user_result = await db.execute(
            select(User).where(
                User.id == old_session.user_id,
                User.deleted_at.is_(None),
            )
        )

        user = user_result.scalar_one_or_none()

        if not user or not user.is_active:

            old_session.revoked_at = utc_now()
            old_session.revocation_reason = "inactive_account"

            await db.commit()

            raise ValueError("User account is inactive")

        # Revoke old session. During the grace period it is already
        # revoked: keep the original time so the period can't be extended.
        if not already_rotated:
            old_session.revoked_at = utc_now()
            old_session.revocation_reason = "rotated"

        old_session.last_used_at = utc_now()

        # Generate a new token in the same family.
        new_raw_token = create_refresh_token()

        new_session = AuthSession(
            user_id=old_session.user_id,
            family_id=old_session.family_id,
            token_hash=hash_refresh_token(new_raw_token),
            expires_at=refresh_expiry(),
            ip_address=ip_address,
            user_agent=user_agent,
        )

        db.add(new_session)

        # Obtain new session ID before linking it to the old one.
        await db.flush()

        if not already_rotated:
            old_session.replaced_by_session_id = new_session.id

        await record_auth_event(
            db=db,
            event_type="REFRESH_SUCCESS",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        try:
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return TokenResponse(
            access_token=create_access_token(user.id, new_session.family_id),
            refresh_token=new_raw_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    @staticmethod
    async def logout(
        db: AsyncSession,
        raw_refresh_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ):

        token_hash = hash_refresh_token(raw_refresh_token)

        session = await get_locked_session(db, token_hash)

        # Logout is idempotent. An invalid or already revoked token
        # should not create a server error.
        if not session:
            return

        # Parallel refreshes can leave several active tokens for one
        # login, so end all of them.
        result = await db.execute(
            update(AuthSession)
            .where(
                AuthSession.family_id == session.family_id,
                AuthSession.revoked_at.is_(None)
            )
            .values(
                revoked_at=utc_now(),
                revocation_reason="logout"
            )
        )

        if result.rowcount == 0:
            return

        await record_auth_event(
            db=db,
            event_type="LOGOUT_SUCCESS",
            user_id=session.user_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.commit()

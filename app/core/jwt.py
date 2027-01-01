import hashlib
import secrets
import uuid

from datetime import datetime, timedelta, timezone

import jwt
from jwt.exceptions import InvalidTokenError

from app.config import settings


def create_access_token(user_id: int, family_id: uuid.UUID) -> str:
    """
    family_id ties the token to its login session, so that
    logging out also invalidates the access token.
    """

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "sid": str(family_id),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def create_refresh_token() -> str:
    """
    Generate a cryptographically secure opaque token.
    """

    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """
    Hash refresh token before database storage.
    """

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def decode_token(token: str) -> dict:

    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={
                "require": ["sub", "sid", "exp", "iat", "type"]
            }
        )

    except InvalidTokenError as error:
        raise ValueError(
            "Invalid or expired access token"
        ) from error

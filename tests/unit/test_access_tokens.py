import uuid

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException

from app.config import settings
from app.core.jwt import create_access_token, decode_token
from app.dependencies import get_current_user


FAMILY_ID = uuid.uuid4()


def make_token(secret=settings.JWT_SECRET_KEY, remove=None, **overrides):
    """Build a signed token, valid unless a claim or the secret is changed."""

    now = datetime.now(timezone.utc)

    payload = {
        "sub": "1",
        "sid": str(FAMILY_ID),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        **overrides,
    }

    if remove:
        del payload[remove]

    return jwt.encode(payload, secret, algorithm=settings.JWT_ALGORITHM)


def test_valid_token_contains_expected_claims():

    payload = decode_token(create_access_token(user_id=42, family_id=FAMILY_ID))

    assert payload["sub"] == "42"
    assert payload["sid"] == str(FAMILY_ID)
    assert payload["type"] == "access"


def test_token_expires_after_configured_minutes():

    payload = decode_token(create_access_token(user_id=42, family_id=FAMILY_ID))

    assert (
        payload["exp"] - payload["iat"]
        == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )


def test_expired_token_is_rejected():

    now = datetime.now(timezone.utc)

    token = make_token(
        iat=now - timedelta(minutes=10),
        exp=now - timedelta(minutes=5),
    )

    with pytest.raises(ValueError):
        decode_token(token)


def test_tampered_payload_is_rejected():

    # Put user 2's payload between user 1's header and signature.
    header, _, signature = make_token(sub="1").split(".")
    other_payload = make_token(sub="2").split(".")[1]

    with pytest.raises(ValueError):
        decode_token(f"{header}.{other_payload}.{signature}")


def test_token_signed_with_wrong_secret_is_rejected():

    token = make_token(secret="a-different-secret-used-only-in-this-test" * 2)

    with pytest.raises(ValueError):
        decode_token(token)


def test_malformed_token_is_rejected():

    with pytest.raises(ValueError):
        decode_token("not-a-jwt")


@pytest.mark.parametrize("claim", ["sub", "sid", "exp", "iat", "type"])
def test_token_missing_required_claim_is_rejected(claim):

    with pytest.raises(ValueError):
        decode_token(make_token(remove=claim))


# decode_token does not check the token type; get_current_user does.
# The tokens below are rejected before any query, so no database is needed.
@pytest.mark.parametrize(
    "overrides",
    [{"type": "refresh"}, {"sub": "not-a-number"}, {"sid": "not-a-uuid"}],
    ids=["wrong-type", "non-numeric-user-id", "invalid-session-id"],
)
async def test_get_current_user_rejects_invalid_claims(overrides):

    with pytest.raises(HTTPException) as error:
        await get_current_user(token=make_token(**overrides), db=None)

    assert error.value.status_code == 401

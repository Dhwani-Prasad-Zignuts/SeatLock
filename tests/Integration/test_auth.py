from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.user import User


CREDENTIALS = {"email": "extra@example.com", "password": "Test@12345"}


async def register_and_login(client):

    await client.post(
        "/api/v1/auth/register",
        json={"name": "Test Buyer", **CREDENTIALS}
    )

    login = await client.post("/api/v1/auth/login", json=CREDENTIALS)

    assert login.status_code == 200

    return login.json()


async def refresh(client, token):
    return await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token}
    )


async def get_profile(client, access_token):
    return await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"}
    )


@pytest.mark.asyncio
async def test_register_user(client):

    response = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "buyer@example.com",
            "password": "Test@12345"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == "buyer@example.com"
    assert "password_hash" not in data


@pytest.mark.asyncio
async def test_duplicate_registration(client):

    payload = {
        "name": "Test Buyer",
        "email": "duplicate@example.com",
        "password": "Test@12345"
    }

    first = await client.post(
        "/api/v1/auth/register",
        json=payload
    )

    second = await client.post(
        "/api/v1/auth/register",
        json=payload
    )

    assert first.status_code == 201
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_login_and_get_profile(client):

    await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "login@example.com",
            "password": "Test@12345"
        }
    )

    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "login@example.com",
            "password": "Test@12345"
        }
    )

    assert login_response.status_code == 200

    tokens = login_response.json()

    assert tokens["access_token"]
    assert tokens["refresh_token"]

    profile_response = await client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": (
                f"Bearer {tokens['access_token']}"
            )
        }
    )

    assert profile_response.status_code == 200
    assert profile_response.json()["email"] == "login@example.com"


@pytest.mark.asyncio
async def test_wrong_password(client):

    await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "wrongpass@example.com",
            "password": "Test@12345"
        }
    )

    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "wrongpass@example.com",
            "password": "WrongPassword123"
        }
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_rotation(client):

    await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "refresh@example.com",
            "password": "Test@12345"
        }
    )

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "refresh@example.com",
            "password": "Test@12345"
        }
    )

    old_token = login.json()["refresh_token"]

    refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_token}
    )

    assert refresh.status_code == 200

    new_token = refresh.json()["refresh_token"]

    assert new_token != old_token


@pytest.mark.asyncio
async def test_old_refresh_token_cannot_be_reused(client, monkeypatch):

    # Without the grace period, any reuse counts as theft.
    monkeypatch.setattr(settings, "REFRESH_REUSE_GRACE_SECONDS", 0)

    await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "reuse@example.com",
            "password": "Test@12345"
        }
    )

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "reuse@example.com",
            "password": "Test@12345"
        }
    )

    old_token = login.json()["refresh_token"]

    first_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_token}
    )

    new_token = first_refresh.json()["refresh_token"]

    second_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_token}
    )

    assert second_refresh.status_code == 401

    # Reuse of old token should revoke the replacement too.
    third_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_token}
    )

    assert third_refresh.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_refresh_token(client):

    await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "logout@example.com",
            "password": "Test@12345"
        }
    )

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "logout@example.com",
            "password": "Test@12345"
        }
    )

    refresh_token = login.json()["refresh_token"]

    logout = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token}
    )

    assert logout.status_code == 204

    refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token}
    )

    assert refresh.status_code == 401


async def test_just_rotated_token_is_accepted_during_grace_period(client):

    tokens = await register_and_login(client)

    first = await refresh(client, tokens["refresh_token"])
    second = await refresh(client, tokens["refresh_token"])

    assert first.status_code == 200
    assert second.status_code == 200

    # Both tabs stay logged in.
    for response in (first, second):
        again = await refresh(client, response.json()["refresh_token"])
        assert again.status_code == 200


async def test_logout_ends_every_token_of_the_login(client):

    tokens = await register_and_login(client)

    first = (await refresh(client, tokens["refresh_token"])).json()
    second = (await refresh(client, tokens["refresh_token"])).json()

    await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": first["refresh_token"]}
    )

    # The grace period must not revive a login that was ended.
    for token in (tokens, first, second):
        response = await refresh(client, token["refresh_token"])
        assert response.status_code == 401


async def test_logout_revokes_access_token(client):

    tokens = await register_and_login(client)
    other_login = (
        await client.post("/api/v1/auth/login", json=CREDENTIALS)
    ).json()

    await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]}
    )

    profile = await get_profile(client, tokens["access_token"])
    assert profile.status_code == 401

    # Logging out of one device leaves the others logged in.
    profile = await get_profile(client, other_login["access_token"])
    assert profile.status_code == 200


async def test_soft_deleted_user_is_locked_out(client, db_session):

    tokens = await register_and_login(client)

    user = await db_session.scalar(
        select(User).where(User.email == CREDENTIALS["email"])
    )
    user.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()

    login = await client.post("/api/v1/auth/login", json=CREDENTIALS)

    assert login.status_code == 401
    assert (await get_profile(client, tokens["access_token"])).status_code == 401
    assert (await refresh(client, tokens["refresh_token"])).status_code == 401


async def test_long_user_agent_is_accepted(client):

    client.headers["User-Agent"] = "x" * 2000

    # Asserts that login succeeds.
    await register_and_login(client)


async def test_blank_name_is_rejected(client):

    response = await client.post(
        "/api/v1/auth/register",
        json={"name": "    ", **CREDENTIALS}
    )

    assert response.status_code == 422


async def test_missing_token_is_rejected(client):

    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401

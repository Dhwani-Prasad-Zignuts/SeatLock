import pytest


@pytest.mark.asyncio
async def test_login_rate_limit(client):

    await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Buyer",
            "email": "ratelimit@example.com",
            "password": "Test@12345"
        }
    )

    # The configured email limit is 10.
    for attempt in range(10):

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "ratelimit@example.com",
                "password": "WrongPassword123"
            }
        )

        assert response.status_code == 401

    # The 11th request should be blocked.
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "ratelimit@example.com",
            "password": "WrongPassword123"
        }
    )

    assert response.status_code == 429

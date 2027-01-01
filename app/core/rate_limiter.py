import hashlib

from fastapi import HTTPException, status
from redis.asyncio import Redis
from redis.exceptions import RedisError
from app.config import settings


RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])

if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end

return count
"""


def email_key(email: str) -> str:
    """
    Avoid putting raw email addresses in Redis keys.
    """

    digest = hashlib.sha256(
        email.lower().encode("utf-8")
    ).hexdigest()

    return f"seatlock:login:email:{digest}"


async def increment_counter(
    redis: Redis,
    key: str
) -> int:

    result = await redis.eval(
        RATE_LIMIT_SCRIPT,
        1,
        key,
        settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
    )

    return int(result)


async def check_login_rate_limit(
    redis: Redis,
    email: str,
    ip_address: str
):
    try:
        ip_count = await increment_counter(
            redis,
            f"seatlock:login:ip:{ip_address}"
        )

        email_count = await increment_counter(
            redis,
            email_key(email)
        )

    except RedisError as error:
        # Fail closed: don't silently disable login protection.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable"
        ) from error

    if (
        ip_count > settings.LOGIN_RATE_LIMIT_IP
        or email_count > settings.LOGIN_RATE_LIMIT_EMAIL
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": str(
                settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
            )}
        )
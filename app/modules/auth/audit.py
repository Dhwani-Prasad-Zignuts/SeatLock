from sqlalchemy.ext.asyncio import AsyncSession
from app.models.auth_security_event import AuthSecurityEvent


async def record_auth_event(
    db: AsyncSession,
    event_type: str,
    user_id: int | None = None,
    email: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict | None = None,
):
    event = AuthSecurityEvent(
        user_id=user_id,
        event_type=event_type,
        email=email,
        ip_address=ip_address,
        user_agent=user_agent,
        details=details,
    )

    db.add(event)

    # Do not commit here. The calling service controls the transaction.
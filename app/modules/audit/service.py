import ipaddress

from dataclasses import dataclass
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


@dataclass(frozen=True)
class Actor:
    """
    Who performs an action. user_id is None for maintenance scripts.
    """

    user_id: int | None
    ip_address: str | None = None

    @classmethod
    def from_request(cls, user_id: int, request: Request) -> "Actor":

        host = request.client.host if request.client else None

        # audit_logs.ip_address only accepts real IP addresses.
        try:
            ip_address = str(ipaddress.ip_address(host)) if host else None
        except ValueError:
            ip_address = None

        return cls(user_id=user_id, ip_address=ip_address)


def record_audit(
    db: AsyncSession,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: int,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
) -> None:
    """
    Add an audit entry to the current transaction.

    Does not commit: the entry is saved together with the change it
    describes, or not at all. Never pass passwords, tokens or secrets.
    """

    db.add(
        AuditLog(
            user_id=actor.user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=old_values,
            new_values=new_values,
            ip_address=actor.ip_address,
        )
    )

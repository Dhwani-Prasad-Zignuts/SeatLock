"""
Appoint the first platform admin, who can then appoint others in the API.

The user must already be registered. Refuses to run once an active
platform admin exists.

Run from the project root:
python -m scripts.bootstrap_platform_admin user@example.com
"""

import asyncio
import sys

from fastapi import HTTPException
from sqlalchemy import select

from app.database import AsyncSessionLocal, engine
from app.models.user import User
from app.modules.roles.assignment_service import GlobalRoleService


async def main(email: str):
    try:
        async with AsyncSessionLocal() as db:

            user_id = await db.scalar(
                select(User.id).where(User.email == email.strip().lower())
            )

            if user_id is None:
                sys.exit("No user is registered with this email.")

            try:
                await GlobalRoleService.bootstrap_platform_admin(db, user_id)
            except HTTPException as error:
                sys.exit(error.detail)

        print(f"User {user_id} is now a platform admin.")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)

    asyncio.run(main(sys.argv[1]))

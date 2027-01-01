"""
Create missing modules and permissions. Safe to run repeatedly.

Run from the project root: python -m scripts.seed_rbac
"""

import asyncio

from app.database import AsyncSessionLocal, engine
from app.modules.roles.provisioning import provision_permission_catalog


async def main():
    try:
        async with AsyncSessionLocal.begin() as db:
            await provision_permission_catalog(db)

        print("Permission catalog created/verified.")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

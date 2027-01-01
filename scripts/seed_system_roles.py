"""
Create missing system roles and their permissions: the global roles, and
the default roles of every existing organization. Safe to run repeatedly.

Run seed_rbac first, then from the project root:
python -m scripts.seed_system_roles

New organizations don't need this script. They get their roles from
provision_organization_roles() when they are created.
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, engine
from app.models.organization import Organization
from app.modules.roles.provisioning import (
    provision_global_roles,
    provision_organization_roles,
)


async def seed_global_roles(db: AsyncSession) -> None:

    roles = await provision_global_roles(db)

    print(f"Global roles processed: {', '.join(roles)}")


async def seed_organization_roles(db: AsyncSession) -> None:

    organization_ids = await db.scalars(
        select(Organization.id)
        .where(Organization.deleted_at.is_(None))
        .order_by(Organization.id)
    )

    for organization_id in organization_ids.all():
        await provision_organization_roles(db, organization_id)

        print(f"Roles processed for organization {organization_id}")


async def main():
    try:
        async with AsyncSessionLocal.begin() as db:
            await seed_global_roles(db)
            await seed_organization_roles(db)

        print("System role seeding completed successfully.")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

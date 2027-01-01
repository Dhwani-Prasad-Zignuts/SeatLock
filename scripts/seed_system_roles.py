import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.database import engine
from app.models.organization import Organization
from app.models.role import Role
from app.models.permission import Permission
from app.models.role_permission import RolePermission


# Global role: Platform Admin
GLOBAL_ROLES = {
    "platform_admin": {
        "name": "Platform Admin",
        "description": "Full platform administration access.",
        "permissions": [
            "users.view",
            "users.manage",
            "organizations.view",
            "organizations.manage",
            "organizations.approve",
            "roles.view",
            "roles.manage",
            "events.view",
            "events.approve",
            "events.publish",
            "payments.view",
            "refunds.view",
            "refunds.manage",
            "support.view",
            "support.manage",
        ],
    }
}


# These roles will be created separately for every organization.
ORGANIZATION_ROLES = {
    "organization_owner": {
        "name": "Organization Owner",
        "description": "Full operational access to their organization.",
        "permissions": [
            "organizations.view",
            "organizations.manage",
            "roles.view",
            "roles.manage",
            "events.view",
            "events.create",
            "events.update",
            "events.delete",
            "events.publish",
            "ticket_types.view",
            "ticket_types.manage",
            "bookings.view",
            "bookings.manage",
            "bookings.cancel",
            "payments.view",
            "refunds.view",
            "refunds.manage",
            "tickets.view",
            "tickets.manage",
            "tickets.scan",
            "gates.manage",
            "support.view",
            "support.manage",
        ],
    },

    "event_manager": {
        "name": "Event Manager",
        "description": "Manages events and ticket types.",
        "permissions": [
            "events.view",
            "events.create",
            "events.update",
            "events.delete",
            "events.publish",
            "ticket_types.view",
            "ticket_types.manage",
            "bookings.view",
            "bookings.manage",
            "tickets.view",
        ],
    },

    "finance_staff": {
        "name": "Finance Staff",
        "description": "Manages payment and refund operations.",
        "permissions": [
            "bookings.view",
            "payments.view",
            "refunds.view",
            "refunds.manage",
        ],
    },

    "gate_staff": {
        "name": "Gate Staff",
        "description": "Verifies tickets at event gates.",
        "permissions": [
            "tickets.view",
            "tickets.scan",
        ],
    },

    "support_agent": {
        "name": "Support Agent",
        "description": "Handles organization support tickets.",
        "permissions": [
            "support.view",
            "support.manage",
            "bookings.view",
            "tickets.view",
        ],
    },
}


async def get_or_create_role(
    db,
    *,
    name: str,
    code: str,
    description: str,
    organization_id: int | None,
) -> Role:

    query = select(Role).where(
        Role.code == code,
        Role.organization_id == organization_id,
    )

    result = await db.execute(query)
    role = result.scalar_one_or_none()

    if role is None:
        role = Role(
            name=name,
            code=code,
            description=description,
            organization_id=organization_id,
            is_system=True,
            is_active=True,
        )

        db.add(role)
        await db.flush()

    return role


async def assign_permissions(
    db,
    role: Role,
    permission_codes: list[str],
):
    for permission_code in permission_codes:

        result = await db.execute(
            select(Permission).where(
                Permission.code == permission_code,
                Permission.is_active.is_(True),
            )
        )

        permission = result.scalar_one_or_none()

        if permission is None:
            raise ValueError(
                f"Permission not found: {permission_code}"
            )

        existing_result = await db.execute(
            select(RolePermission).where(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == permission.id,
            )
        )

        existing_assignment = existing_result.scalar_one_or_none()

        if existing_assignment is None:
            db.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=permission.id,
                )
            )


async def seed_global_roles(db):
    for role_code, role_data in GLOBAL_ROLES.items():

        role = await get_or_create_role(
            db,
            name=role_data["name"],
            code=role_code,
            description=role_data["description"],
            organization_id=None,
        )

        await assign_permissions(
            db,
            role,
            role_data["permissions"],
        )

        print(f"Global role processed: {role_code}")


async def seed_organization_roles(db):
    result = await db.execute(
        select(Organization.id)
    )

    organization_ids = result.scalars().all()

    for organization_id in organization_ids:

        for role_code, role_data in ORGANIZATION_ROLES.items():

            role = await get_or_create_role(
                db,
                name=role_data["name"],
                code=role_code,
                description=role_data["description"],
                organization_id=organization_id,
            )

            await assign_permissions(
                db,
                role,
                role_data["permissions"],
            )

        print(
            f"Organization roles processed for organization "
            f"{organization_id}"
        )


async def main():
    SessionLocal = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    try:
        async with SessionLocal() as db:
            try:
                await seed_global_roles(db)
                await seed_organization_roles(db)

                await db.commit()

                print("\nSystem role seeding completed successfully.")

            except Exception:
                await db.rollback()
                raise

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
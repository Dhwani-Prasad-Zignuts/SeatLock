import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.database import engine
from app.models.permission import Module, Permission


MODULES = {
    "users": "User Management",
    "organizations": "Organization Management",
    "roles": "Role and Permission Management",
    "events": "Event Management",
    "ticket_types": "Ticket Type Management",
    "bookings": "Booking Management",
    "payments": "Payment Management",
    "refunds": "Refund Management",
    "tickets": "Ticket Management",
    "entry": "Entry and Gate Management",
    "support": "Support Management",
}


PERMISSIONS = {
    "users": [
        ("users.view", "View users"),
        ("users.manage", "Manage users"),
    ],
    "organizations": [
        ("organizations.view", "View organizations"),
        ("organizations.manage", "Manage organizations"),
        ("organizations.approve", "Approve organizations"),
    ],
    "roles": [
        ("roles.view", "View roles and permissions"),
        ("roles.manage", "Manage roles and permission assignments"),
    ],
    "events": [
        ("events.view", "View events"),
        ("events.create", "Create events"),
        ("events.update", "Update events"),
        ("events.delete", "Delete events"),
        ("events.approve", "Approve events"),
        ("events.publish", "Publish events"),
    ],
    "ticket_types": [
        ("ticket_types.view", "View ticket types"),
        ("ticket_types.manage", "Manage ticket types"),
    ],
    "bookings": [
        ("bookings.view", "View bookings"),
        ("bookings.manage", "Manage bookings"),
        ("bookings.cancel", "Cancel bookings"),
    ],
    "payments": [
        ("payments.view", "View payments"),
    ],
    "refunds": [
        ("refunds.view", "View refunds"),
        ("refunds.manage", "Manage refunds"),
    ],
    "tickets": [
        ("tickets.view", "View tickets"),
        ("tickets.manage", "Manage tickets"),
    ],
    "entry": [
        ("tickets.scan", "Scan and verify tickets"),
        ("gates.manage", "Manage event gates and devices"),
    ],
    "support": [
        ("support.view", "View support tickets"),
        ("support.manage", "Manage support tickets"),
    ],
}


async def seed_rbac():
    SessionLocal = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with SessionLocal() as db:
        try:
            module_objects = {}

            # 1. Create modules if they do not exist.
            for module_code, module_name in MODULES.items():

                result = await db.execute(
                    select(Module).where(
                        Module.code == module_code
                    )
                )

                module = result.scalar_one_or_none()

                if module is None:
                    module = Module(
                        name=module_name,
                        code=module_code,
                        is_active=True,
                    )

                    db.add(module)
                    await db.flush()

                module_objects[module_code] = module

            # 2. Create permissions if they do not exist.
            for module_code, permission_list in PERMISSIONS.items():

                module = module_objects[module_code]

                for permission_code, description in permission_list:

                    result = await db.execute(
                        select(Permission).where(
                            Permission.code == permission_code
                        )
                    )

                    permission = result.scalar_one_or_none()

                    if permission is None:
                        permission = Permission(
                            module_id=module.id,
                            name=description,
                            code=permission_code,
                            description=description,
                            is_active=True,
                        )

                        db.add(permission)

            await db.commit()

            print("RBAC seed completed successfully.")

            module_count = await db.scalar(
                select(Module.id)
            )

            permission_count = await db.scalar(
                select(Permission.id)
            )

            print("Permission catalog created/verified.")

        except Exception:
            await db.rollback()
            raise


async def main():
    try:
        await seed_rbac()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
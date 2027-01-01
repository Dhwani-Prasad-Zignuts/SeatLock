from types import SimpleNamespace

import pytest_asyncio
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user_role import UserRole
from app.modules.roles.provisioning import provision_permission_catalog
from app.shared.enums import OrganizationStatus

from scripts.seed_system_roles import (
    seed_global_roles,
    seed_organization_roles,
)


PASSWORD = "Test@12345"


def roles_url(organization):
    return f"/api/v1/organizations/{organization.id}/roles"


@pytest_asyncio.fixture
async def rbac(client, db_session):
    """
    Two organizations with the real seeded roles, plus helpers.
    """

    db = db_session

    await provision_permission_catalog(db)

    org = Organization(name="Org A", status=OrganizationStatus.ACTIVE)
    other_org = Organization(name="Org B", status=OrganizationStatus.ACTIVE)

    db.add_all([org, other_org])
    await db.flush()

    await seed_global_roles(db)
    await seed_organization_roles(db)
    await db.commit()

    permission_ids = dict(
        (await db.execute(select(Permission.code, Permission.id))).all()
    )

    async def get_role(code, organization=None):
        return await db.scalar(
            select(Role).where(
                Role.code == code,
                Role.organization_id == (
                    organization.id if organization else None
                ),
            )
        )

    async def login_as(name):
        """Register a user and return their ID and auth headers."""

        credentials = {
            "email": f"{name}@example.com",
            "password": PASSWORD,
        }

        user = await client.post(
            "/api/v1/auth/register",
            json={"name": name, **credentials},
        )
        login = await client.post("/api/v1/auth/login", json=credentials)

        return user.json()["id"], {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }

    async def member(role_code, organization=org, name=None):
        """Log in as a new member and return (membership, headers)."""

        user_id, headers = await login_as(name or role_code)
        role = await get_role(role_code, organization)

        membership = OrganizationMember(
            organization_id=organization.id,
            user_id=user_id,
            role_id=role.id,
        )
        db.add(membership)
        await db.commit()

        return membership, headers

    async def platform_admin():

        _, headers = await global_user("platform_admin", "admin")

        return headers

    async def global_user(role_code, name):
        """Log in as a new user with a global role."""

        user_id, headers = await login_as(name)
        role = await get_role(role_code)

        db.add(UserRole(user_id=user_id, role_id=role.id))
        await db.commit()

        return user_id, headers

    async def global_role(code, permissions):
        """Create a custom global role directly in the database."""

        role = Role(name=code, code=code)
        db.add(role)
        await db.flush()

        for permission in permissions:
            db.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=permission_ids[permission],
                )
            )
        await db.commit()

        return role

    async def audit_logs(action):
        result = await db.scalars(
            select(AuditLog)
            .where(AuditLog.action == action)
            .order_by(AuditLog.id)
        )

        return list(result.all())

    async def create_role(headers, code, permissions):
        """Create a custom role through the API and return its ID."""

        created = await client.post(
            roles_url(org),
            headers=headers,
            json={"name": code, "code": code},
        )
        assert created.status_code == 201

        role_id = created.json()["id"]

        updated = await set_permissions(headers, role_id, permissions)
        assert updated.status_code == 200

        return role_id

    async def set_permissions(headers, role_id, permissions):
        return await client.put(
            f"{roles_url(org)}/{role_id}/permissions",
            headers=headers,
            json={
                "permission_ids": [permission_ids[p] for p in permissions]
            },
        )

    async def get_permissions(headers, role_id):

        response = await client.get(
            f"{roles_url(org)}/{role_id}",
            headers=headers,
        )

        return {p["code"] for p in response.json()["permissions"]}

    return SimpleNamespace(
        org=org,
        other_org=other_org,
        permission_ids=permission_ids,
        get_role=get_role,
        login_as=login_as,
        member=member,
        platform_admin=platform_admin,
        global_user=global_user,
        global_role=global_role,
        audit_logs=audit_logs,
        create_role=create_role,
        set_permissions=set_permissions,
        get_permissions=get_permissions,
    )

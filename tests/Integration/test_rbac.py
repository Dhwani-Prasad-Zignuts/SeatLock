from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.permission import Module, Permission
from app.models.role import Role
from app.models.user_role import UserRole
from app.shared.enums import OrganizationStatus

from scripts.seed_rbac import MODULES, PERMISSIONS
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

    for module_code, module_name in MODULES.items():

        module = Module(name=module_name, code=module_code)
        db.add(module)
        await db.flush()

        for code, description in PERMISSIONS[module_code]:
            db.add(
                Permission(
                    module_id=module.id,
                    name=description,
                    code=code,
                )
            )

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

    async def member(role_code, organization=org):
        """Log in as a new member and return (membership, headers)."""

        user_id, headers = await login_as(role_code)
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

        user_id, headers = await login_as("admin")
        role = await get_role("platform_admin")

        db.add(UserRole(user_id=user_id, role_id=role.id))
        await db.commit()

        return headers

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
        get_role=get_role,
        login_as=login_as,
        member=member,
        platform_admin=platform_admin,
        create_role=create_role,
        set_permissions=set_permissions,
        get_permissions=get_permissions,
    )


# --------------------------------------------------
# WHO CAN ACCESS WHAT
# --------------------------------------------------

async def test_request_without_token_is_rejected(client, rbac):

    response = await client.get(roles_url(rbac.org))

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role_code, view_roles, create_event",
    [
        ("organization_owner", 200, 200),
        ("event_manager", 403, 200),
        ("finance_staff", 403, 403),
        ("gate_staff", 403, 403),
        ("support_agent", 403, 403),
    ],
)
async def test_system_role_access(
    client, rbac, role_code, view_roles, create_event
):

    _, headers = await rbac.member(role_code)

    response = await client.get(roles_url(rbac.org), headers=headers)
    assert response.status_code == view_roles

    response = await client.post(
        f"/api/v1/organizations/{rbac.org.id}/events",
        headers=headers,
    )
    assert response.status_code == create_event


async def test_user_without_membership_is_forbidden(client, rbac):

    _, headers = await rbac.login_as("outsider")

    response = await client.get(roles_url(rbac.org), headers=headers)

    assert response.status_code == 403


async def test_owner_cannot_access_another_organization(client, rbac):

    _, headers = await rbac.member("organization_owner")

    # A query parameter must not override the organization in the path.
    for query in ("", f"?organization_id={rbac.org.id}"):

        response = await client.get(
            roles_url(rbac.other_org) + query,
            headers=headers,
        )

        assert response.status_code == 403


async def test_role_of_another_organization_is_not_found(client, rbac):

    _, headers = await rbac.member("organization_owner")
    foreign_role = await rbac.get_role("gate_staff", rbac.other_org)

    response = await client.get(
        f"{roles_url(rbac.org)}/{foreign_role.id}",
        headers=headers,
    )

    assert response.status_code == 404


async def test_global_permission(client, rbac):

    admin = await rbac.platform_admin()
    _, owner = await rbac.member("organization_owner")

    for organization in (rbac.org, rbac.other_org):
        response = await client.get(roles_url(organization), headers=admin)
        assert response.status_code == 200

    response = await client.get("/api/v1/admin/users", headers=admin)
    assert response.status_code == 200

    # An organization role is never enough for a global permission.
    response = await client.get("/api/v1/admin/users", headers=owner)
    assert response.status_code == 403


# --------------------------------------------------
# INACTIVE, SUSPENDED AND DELETED RECORDS
# --------------------------------------------------

@pytest.mark.parametrize(
    "record, field, value",
    [
        ("organization", "status", OrganizationStatus.PENDING),
        ("organization", "status", OrganizationStatus.SUSPENDED),
        ("organization", "is_active", False),
        ("organization", "deleted_at", datetime.now(timezone.utc)),
        ("membership", "is_active", False),
        ("membership", "deleted_at", datetime.now(timezone.utc)),
        ("role", "is_active", False),
        ("role", "deleted_at", datetime.now(timezone.utc)),
    ],
)
async def test_unavailable_record_removes_access(
    client, db_session, rbac, record, field, value
):

    membership, headers = await rbac.member("organization_owner")

    response = await client.get(roles_url(rbac.org), headers=headers)
    assert response.status_code == 200

    target = {
        "organization": rbac.org,
        "membership": membership,
        "role": await rbac.get_role("organization_owner", rbac.org),
    }[record]

    setattr(target, field, value)
    await db_session.commit()

    response = await client.get(roles_url(rbac.org), headers=headers)
    assert response.status_code == 403


async def test_platform_admin_can_access_suspended_organization(
    client, db_session, rbac
):

    headers = await rbac.platform_admin()

    rbac.org.status = OrganizationStatus.SUSPENDED
    await db_session.commit()

    response = await client.get(roles_url(rbac.org), headers=headers)

    assert response.status_code == 200


# --------------------------------------------------
# GRANTING PERMISSIONS
# --------------------------------------------------

async def test_user_cannot_grant_permissions_they_lack(
    client, db_session, rbac
):

    _, owner = await rbac.member("organization_owner")

    role_id = await rbac.create_role(
        owner, "role_admin", ["roles.view", "roles.manage"]
    )

    user_id, headers = await rbac.login_as("delegate")
    db_session.add(
        OrganizationMember(
            organization_id=rbac.org.id,
            user_id=user_id,
            role_id=role_id,
        )
    )
    await db_session.commit()

    response = await rbac.set_permissions(
        headers, role_id, ["roles.view", "roles.manage", "refunds.manage"]
    )

    assert response.status_code == 403
    assert await rbac.get_permissions(owner, role_id) == {
        "roles.view",
        "roles.manage",
    }

    # They can still edit a role that already has more than they do,
    # as long as they don't add anything they lack.
    other_role = await rbac.create_role(
        owner, "refund_team", ["refunds.view", "refunds.manage"]
    )

    response = await rbac.set_permissions(
        headers, other_role, ["refunds.view", "roles.view"]
    )

    assert response.status_code == 200
    assert await rbac.get_permissions(owner, other_role) == {
        "refunds.view",
        "roles.view",
    }


async def test_owner_cannot_grant_platform_permissions(rbac):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", ["events.view"])

    response = await rbac.set_permissions(owner, role_id, ["events.approve"])

    assert response.status_code == 403


async def test_unknown_permission_is_rejected(client, rbac):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", ["events.view"])

    response = await client.put(
        f"{roles_url(rbac.org)}/{role_id}/permissions",
        headers=owner,
        json={"permission_ids": [999999]},
    )

    assert response.status_code == 400


# --------------------------------------------------
# MANAGING ROLES
# --------------------------------------------------

async def test_system_role_cannot_be_changed(client, rbac):

    _, owner = await rbac.member("organization_owner")
    role = await rbac.get_role("gate_staff", rbac.org)
    url = f"{roles_url(rbac.org)}/{role.id}"

    responses = [
        await client.patch(url, headers=owner, json={"name": "Changed"}),
        await client.delete(url, headers=owner),
        await rbac.set_permissions(owner, role.id, ["events.view"]),
    ]

    assert [r.status_code for r in responses] == [403, 403, 403]


async def test_duplicate_role_code_is_rejected(client, rbac):

    _, owner = await rbac.member("organization_owner")
    await rbac.create_role(owner, "custom", ["events.view"])

    response = await client.post(
        roles_url(rbac.org),
        headers=owner,
        json={"name": "Again", "code": "custom"},
    )

    assert response.status_code == 409


async def test_role_in_use_cannot_be_deactivated(client, db_session, rbac):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", ["events.view"])
    url = f"{roles_url(rbac.org)}/{role_id}"

    user_id, _ = await rbac.login_as("member")
    membership = OrganizationMember(
        organization_id=rbac.org.id,
        user_id=user_id,
        role_id=role_id,
    )
    db_session.add(membership)
    await db_session.commit()

    response = await client.delete(url, headers=owner)
    assert response.status_code == 409

    membership.is_active = False
    await db_session.commit()

    response = await client.delete(url, headers=owner)
    assert response.status_code == 204


async def test_blank_role_name_is_rejected(client, rbac):

    _, owner = await rbac.member("organization_owner")

    response = await client.post(
        roles_url(rbac.org),
        headers=owner,
        json={"name": "   ", "code": "blank"},
    )

    assert response.status_code == 422


async def test_ids_too_large_for_the_database_are_rejected(client, rbac):

    _, owner = await rbac.member("organization_owner")
    too_large = 2**31

    response = await client.get(
        f"/api/v1/organizations/{too_large}/roles",
        headers=owner,
    )
    assert response.status_code == 400

    response = await client.get(
        f"{roles_url(rbac.org)}/{too_large}",
        headers=owner,
    )
    assert response.status_code == 422

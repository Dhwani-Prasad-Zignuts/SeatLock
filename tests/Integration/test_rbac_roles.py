"""Role management, permission management, authorization and seeding."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, update

from app.config import settings
from app.core.permissions import (
    authorize_organization,
    authorize_resource,
    has_organization_permission,
    has_permission,
)
from app.main import app
from app.models.organization import Organization
from app.models.permission import Module, Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user import User
from app.modules.roles.provisioning import (
    provision_global_roles,
    provision_organization_roles,
    provision_permission_catalog,
)
from app.shared.enums import OrganizationStatus

from tests.Integration.conftest import roles_url


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

async def test_every_rbac_endpoint_requires_authentication(client):

    public = {"/api/v1/auth/" + p for p in (
        "register", "login", "refresh", "logout"
    )}
    checked = 0

    for path, operations in app.openapi()["paths"].items():
        if path in public:
            continue

        for parameter in (
            "{organization_id}", "{user_id}", "{role_id}"
        ):
            path = path.replace(parameter, "1")

        for method in operations:
            response = await client.request(method, path)
            assert response.status_code == 401, (method, path)
            checked += 1

    assert checked >= 19


async def test_bad_tokens_are_rejected(client, rbac):

    _, owner = await rbac.member("organization_owner")
    token = owner["Authorization"].removeprefix("Bearer ")

    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
    past = datetime.now(timezone.utc) - timedelta(minutes=1)

    expired = jwt.encode(
        {**payload, "exp": past},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    forged = jwt.encode(
        payload,
        "x" * 64,
        algorithm=settings.JWT_ALGORITHM,
    )

    for bad_token in (expired, forged, "garbage"):
        response = await client.get(
            roles_url(rbac.org),
            headers={"Authorization": f"Bearer {bad_token}"},
        )
        assert response.status_code == 401


async def test_inactive_user_is_rejected(client, db_session, rbac):

    membership, owner = await rbac.member("organization_owner")

    await db_session.execute(
        update(User)
        .where(User.id == membership.user_id)
        .values(is_active=False)
    )
    await db_session.commit()

    response = await client.get(roles_url(rbac.org), headers=owner)
    assert response.status_code == 401

    # The engine itself also denies them, for callers without a request.
    assert not await has_permission(
        db_session, membership.user_id, rbac.org.id, "roles.view"
    )


# --------------------------------------------------
# ROLES
# --------------------------------------------------

async def test_role_lifecycle_is_audited(client, rbac):

    membership, owner = await rbac.member("organization_owner")

    created = await client.post(
        roles_url(rbac.org),
        headers=owner,
        json={"name": "Box Office", "code": "box_office",
              "description": "Sells tickets"},
    )
    assert created.status_code == 201
    role_id = created.json()["id"]
    url = f"{roles_url(rbac.org)}/{role_id}"

    listed = await client.get(roles_url(rbac.org), headers=owner)
    assert role_id in [role["id"] for role in listed.json()]

    # Only the fields that were sent change.
    response = await client.patch(
        url, headers=owner, json={"name": "Counter"}
    )
    assert response.json()["name"] == "Counter"
    assert response.json()["description"] == "Sells tickets"

    response = await client.patch(
        url, headers=owner, json={"description": None}
    )
    assert response.json()["description"] is None

    assert (await client.delete(url, headers=owner)).status_code == 204
    assert (await client.delete(url, headers=owner)).status_code == 204

    response = await client.get(url, headers=owner)
    assert response.json()["is_active"] is False

    response = await client.patch(
        url, headers=owner, json={"is_active": True}
    )
    assert response.json()["is_active"] is True

    [entry] = await rbac.audit_logs("role.created")
    assert entry.user_id == membership.user_id
    assert entry.entity_id == role_id
    assert entry.new_values["organization_id"] == rbac.org.id
    assert str(entry.ip_address) == "127.0.0.1"

    updates = await rbac.audit_logs("role.updated")
    assert [
        (log.old_values["name"], log.new_values["name"]) for log in updates
    ] == [("Box Office", "Counter"), ("Counter", "Counter")]

    # The second delete changed nothing, so it is not logged.
    assert len(await rbac.audit_logs("role.deactivated")) == 1
    assert len(await rbac.audit_logs("role.activated")) == 1


@pytest.mark.parametrize("code", ["organization_owner", "platform_admin"])
async def test_system_role_codes_are_reserved(client, db_session, rbac, code):

    # An organization without default roles, so no duplicate exists yet.
    organization = Organization(
        name="Org C", status=OrganizationStatus.ACTIVE
    )
    db_session.add(organization)
    await db_session.commit()

    response = await client.post(
        roles_url(organization),
        headers=await rbac.platform_admin(),
        json={"name": "Fake", "code": code},
    )

    assert response.status_code == 409


async def test_global_role_is_not_reachable_through_an_organization(
    client, rbac
):

    admin = await rbac.platform_admin()
    role = await rbac.get_role("platform_admin")
    url = f"{roles_url(rbac.org)}/{role.id}"

    responses = [
        await client.get(url, headers=admin),
        await client.get(f"{url}/permissions", headers=admin),
        await client.patch(url, headers=admin, json={"name": "Changed"}),
        await client.delete(url, headers=admin),
        await client.put(
            f"{url}/permissions", headers=admin, json={"permission_ids": []}
        ),
    ]

    assert [r.status_code for r in responses] == [404] * 5


async def test_missing_or_deleted_organization_is_not_found(
    client, db_session, rbac
):

    admin = await rbac.platform_admin()

    rbac.org.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()

    role = await rbac.get_role("gate_staff", rbac.org)

    for url in (
        roles_url(rbac.org),
        f"{roles_url(rbac.org)}/{role.id}",
        "/api/v1/organizations/999999/roles",
    ):
        response = await client.get(url, headers=admin)
        assert response.status_code == 404


async def test_deleted_role_is_hidden_but_keeps_its_code(
    client, db_session, rbac
):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", [])

    await db_session.execute(
        update(Role)
        .where(Role.id == role_id)
        .values(deleted_at=datetime.now(timezone.utc))
    )
    await db_session.commit()

    listed = await client.get(roles_url(rbac.org), headers=owner)
    assert role_id not in [role["id"] for role in listed.json()]

    response = await client.get(
        f"{roles_url(rbac.org)}/{role_id}", headers=owner
    )
    assert response.status_code == 404

    response = await client.post(
        roles_url(rbac.org),
        headers=owner,
        json={"name": "Again", "code": "custom"},
    )
    assert response.status_code == 409


# --------------------------------------------------
# PERMISSIONS
# --------------------------------------------------

async def test_replace_and_clear_permissions(client, rbac):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(
        owner, "custom", ["events.view", "events.create"]
    )
    url = f"{roles_url(rbac.org)}/{role_id}/permissions"

    # Duplicate IDs are accepted once.
    response = await rbac.set_permissions(
        owner, role_id, ["events.view", "events.view", "bookings.view"]
    )
    assert response.status_code == 200
    assert len(response.json()["permission_ids"]) == 2

    response = await client.get(url, headers=owner)
    assert [p["code"] for p in response.json()] == [
        "bookings.view",
        "events.view",
    ]

    response = await client.put(
        url, headers=owner, json={"permission_ids": []}
    )
    assert response.status_code == 200
    assert response.json()["permission_ids"] == []
    assert (await client.get(url, headers=owner)).json() == []

    logs = await rbac.audit_logs("role.permissions_replaced")
    assert logs[1].new_values["added"] == ["bookings.view"]
    assert logs[1].new_values["removed"] == ["events.create"]
    assert logs[2].new_values["permissions"] == []

    # The field itself is still required.
    response = await client.put(url, headers=owner, json={})
    assert response.status_code == 422


async def test_rejected_replacement_changes_nothing(client, rbac):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", ["events.view"])

    response = await client.put(
        f"{roles_url(rbac.org)}/{role_id}/permissions",
        headers=owner,
        json={
            "permission_ids": [
                rbac.permission_ids["bookings.view"], 999999
            ]
        },
    )

    assert response.status_code == 400
    assert await rbac.get_permissions(owner, role_id) == {"events.view"}


@pytest.mark.parametrize(
    "code",
    ["users.manage", "organizations.approve", "organizations.manage"],
)
async def test_restricted_permissions_cannot_be_added_to_custom_roles(
    rbac, code
):

    membership, owner = await rbac.member("organization_owner")
    admin = await rbac.platform_admin()
    role_id = await rbac.create_role(owner, "custom", ["events.view"])

    # Not even by someone who holds the permission.
    for headers in (owner, admin):
        response = await rbac.set_permissions(headers, role_id, [code])
        assert response.status_code == 403

    assert await rbac.get_permissions(owner, role_id) == {"events.view"}

    denied = await rbac.audit_logs("rbac.escalation_denied")
    assert len(denied) == 2
    assert denied[0].user_id == membership.user_id
    assert denied[0].entity_id == role_id
    assert denied[0].new_values["permissions"] == [code]


@pytest.mark.parametrize("model", [Permission, Module])
async def test_inactive_permission_or_module(
    client, db_session, rbac, model
):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(
        owner, "custom", ["events.view", "events.create"]
    )
    create_event = f"/api/v1/organizations/{rbac.org.id}/events"

    response = await client.post(create_event, headers=owner)
    assert response.status_code == 200

    code = "events.create" if model is Permission else "events"
    await db_session.execute(
        update(model).where(model.code == code).values(is_active=False)
    )
    await db_session.commit()

    # It no longer authorizes anyone.
    response = await client.post(create_event, headers=owner)
    assert response.status_code == 403

    # It is hidden from the catalog and from roles.
    catalog = await client.get("/api/v1/permissions", headers=owner)
    assert "events.create" not in {p["code"] for p in catalog.json()}
    assert "events.create" not in await rbac.get_permissions(owner, role_id)

    modules = await client.get("/api/v1/modules", headers=owner)
    assert ("events" in {m["code"] for m in modules.json()}) == (
        model is Permission
    )

    # It can't be assigned.
    response = await rbac.set_permissions(owner, role_id, ["events.create"])
    assert response.status_code == 400


async def test_revoked_permission_stops_working_immediately(
    client, db_session, rbac
):

    membership, headers = await rbac.member("gate_staff")
    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", ["roles.view"])

    membership.role_id = role_id
    await db_session.commit()

    response = await client.get(roles_url(rbac.org), headers=headers)
    assert response.status_code == 200

    await rbac.set_permissions(owner, role_id, [])

    response = await client.get(roles_url(rbac.org), headers=headers)
    assert response.status_code == 403


async def test_permission_catalog(client, rbac):

    _, headers = await rbac.login_as("anyone")

    response = await client.get("/api/v1/permissions", headers=headers)
    permissions = {p["code"]: p for p in response.json()}

    def policy(code):
        return permissions[code]["scope"], permissions[code]["is_assignable"]

    assert len(permissions) == 27
    assert policy("users.view") == ("global", False)
    assert policy("organizations.manage") == ("organization", False)
    assert policy("events.view") == ("organization", True)


# --------------------------------------------------
# AUTHORIZATION ENGINE
# --------------------------------------------------

async def test_global_role_only_crosses_organizations_where_allowed(
    db_session, rbac
):

    await rbac.global_role(
        "operations", ["events.view", "events.update", "tickets.scan"]
    )
    user_id, _ = await rbac.global_user("operations", "operator")

    async def allowed(code):
        return await has_permission(
            db_session, user_id, rbac.org.id, code
        )

    assert await allowed("events.view")
    assert not await allowed("events.update")
    assert not await allowed("tickets.scan")
    assert not await allowed("roles.view")


async def test_platform_permission_never_works_through_organization_role(
    db_session, rbac
):

    membership, _ = await rbac.member("organization_owner")

    # A bad mapping, added around the API.
    db_session.add(
        RolePermission(
            role_id=membership.role_id,
            permission_id=rbac.permission_ids["events.approve"],
        )
    )
    await db_session.commit()

    assert not await has_organization_permission(
        db_session, membership.user_id, rbac.org.id, "events.approve"
    )


async def test_conflicting_organization_ids_are_rejected(rbac):

    from starlette.requests import Request

    from app.dependencies import get_requested_organization_id

    def read(query, path=None):
        return get_requested_organization_id(
            Request({
                "type": "http",
                "query_string": query.encode(),
                "path_params": path or {},
            })
        )

    assert read("organization_id=1") == "1"
    assert read("organization_id=1&org_id=1") == "1"
    assert read("organization_id=1", {"organization_id": "2"}) == "2"
    assert read("") is None

    for query in (
        "organization_id=1&org_id=2",
        "organization_id=1&organization_id=2",
    ):
        with pytest.raises(HTTPException) as error:
            read(query)
        assert error.value.status_code == 400


async def test_authorize_resource(db_session, rbac):

    manager, _ = await rbac.member("event_manager")
    gate, _ = await rbac.member("gate_staff")

    own = SimpleNamespace(organization_id=rbac.org.id, deleted_at=None)
    foreign = SimpleNamespace(organization_id=rbac.other_org.id)
    deleted = SimpleNamespace(
        organization_id=rbac.org.id,
        deleted_at=datetime.now(timezone.utc),
    )

    async def status_for(user_id, resource):
        try:
            result = await authorize_resource(
                db_session, user_id, resource, "events.update"
            )
        except HTTPException as error:
            return error.status_code

        assert result is resource
        return 200

    assert await status_for(manager.user_id, own) == 200
    assert await status_for(gate.user_id, own) == 403

    # Foreign, deleted and missing resources look the same.
    for resource in (foreign, deleted, None):
        assert await status_for(manager.user_id, resource) == 404

    await authorize_organization(
        db_session, manager.user_id, rbac.org.id, "events.update"
    )
    with pytest.raises(HTTPException):
        await authorize_organization(
            db_session, manager.user_id, rbac.other_org.id, "events.update"
        )


# --------------------------------------------------
# SEEDING
# --------------------------------------------------

async def count_rows(db):
    return [
        await db.scalar(select(func.count()).select_from(model))
        for model in (Module, Permission, Role, RolePermission)
    ]


async def test_provisioning_is_idempotent(db_session, rbac):

    before = await count_rows(db_session)

    await provision_permission_catalog(db_session)
    await provision_global_roles(db_session)
    roles = await provision_organization_roles(db_session, rbac.org.id)
    await db_session.commit()

    assert await count_rows(db_session) == before
    assert roles["organization_owner"].organization_id == rbac.org.id
    assert all(role.is_system for role in roles.values())


async def test_provisioning_works_without_organizations(db_session):

    await provision_permission_catalog(db_session)
    await provision_global_roles(db_session)
    await db_session.commit()

    assert await count_rows(db_session) == [11, 27, 1, 15]


async def test_provisioning_does_not_reactivate_permissions(
    db_session, rbac
):

    permission_id = rbac.permission_ids["refunds.manage"]

    await db_session.execute(
        update(Permission)
        .where(Permission.id == permission_id)
        .values(is_active=False)
    )

    # A new organization can still be created meanwhile.
    organization = Organization(name="Org C")
    db_session.add(organization)
    await db_session.flush()

    await provision_permission_catalog(db_session)
    await provision_organization_roles(db_session, organization.id)
    await db_session.commit()

    assert not await db_session.scalar(
        select(Permission.is_active).where(Permission.id == permission_id)
    )


async def test_provisioning_refuses_to_take_over_a_custom_role(
    db_session, rbac
):

    organization = Organization(name="Org C")
    db_session.add(organization)
    await db_session.flush()

    db_session.add(
        Role(
            organization_id=organization.id,
            name="Mine",
            code="gate_staff",
        )
    )
    await db_session.flush()

    with pytest.raises(ValueError, match="custom role"):
        await provision_organization_roles(db_session, organization.id)

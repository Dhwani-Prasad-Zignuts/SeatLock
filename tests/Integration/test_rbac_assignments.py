"""Assigning organization roles and global roles."""

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.models.organization_member import OrganizationMember
from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole
from app.modules.audit.service import Actor
from app.modules.roles.assignment_service import (
    GlobalRoleService,
    MemberRoleService,
)

from tests.Integration.conftest import roles_url


def member_url(membership):
    return (
        f"/api/v1/organizations/{membership.organization_id}"
        f"/members/{membership.user_id}/role"
    )


def admin_url(user_id, role=None):
    url = f"/api/v1/admin/users/{user_id}/roles"

    return f"{url}/{role.id}" if role else url


async def reload(db, record):
    await db.refresh(record)
    return record


# --------------------------------------------------
# ORGANIZATION ROLES
# --------------------------------------------------

async def test_change_deactivate_and_assign_member_role(
    client, db_session, rbac
):

    owner_membership, owner = await rbac.member("organization_owner")
    member, headers = await rbac.member("gate_staff")
    manager = await rbac.get_role("event_manager", rbac.org)
    support = await rbac.get_role("support_agent", rbac.org)
    url = member_url(member)
    create_event = f"/api/v1/organizations/{rbac.org.id}/events"

    async def can_create_event():
        response = await client.post(create_event, headers=headers)
        return response.status_code == 200

    assert not await can_create_event()

    response = await client.patch(
        url, headers=owner, json={"role_id": manager.id}
    )
    assert response.status_code == 200
    assert response.json() == {
        "organization_id": rbac.org.id,
        "user_id": member.user_id,
        "role_id": manager.id,
        "role_code": "event_manager",
        "role_name": "Event Manager",
        "is_active": True,
    }
    assert await can_create_event()

    # A member with an active role can't be assigned another one.
    response = await client.post(
        url, headers=owner, json={"role_id": support.id}
    )
    assert response.status_code == 409

    assert (await client.delete(url, headers=owner)).status_code == 204
    assert (await client.delete(url, headers=owner)).status_code == 204
    assert not await can_create_event()

    # The membership is kept.
    await reload(db_session, member)
    assert (member.is_active, member.role_id) == (False, manager.id)
    assert member.deleted_at is None
    assert member.updated_by == owner_membership.user_id

    response = await client.patch(
        url, headers=owner, json={"role_id": support.id}
    )
    assert response.status_code == 409

    response = await client.post(
        url, headers=owner, json={"role_id": support.id}
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is True

    [changed] = await rbac.audit_logs("member_role.changed")
    assert changed.user_id == owner_membership.user_id
    assert changed.entity_id == member.id
    assert changed.old_values["role_code"] == "gate_staff"
    assert changed.new_values["role_code"] == "event_manager"

    [deactivated] = await rbac.audit_logs("member_role.deactivated")
    assert deactivated.new_values["is_active"] is False

    [assigned] = await rbac.audit_logs("member_role.assigned")
    assert assigned.new_values["role_code"] == "support_agent"


async def test_unsuitable_roles_cannot_be_assigned(
    client, db_session, rbac
):

    _, owner = await rbac.member("organization_owner")
    member, _ = await rbac.member("gate_staff")
    original_role_id = member.role_id

    inactive_id = await rbac.create_role(owner, "inactive", [])
    await client.delete(
        f"{roles_url(rbac.org)}/{inactive_id}", headers=owner
    )

    deleted_id = await rbac.create_role(owner, "deleted", [])
    await db_session.execute(
        update(Role)
        .where(Role.id == deleted_id)
        .values(deleted_at=func.now())
    )
    await db_session.commit()

    global_role = await rbac.get_role("platform_admin")
    foreign_role = await rbac.get_role("gate_staff", rbac.other_org)

    for role_id, expected in (
        (global_role.id, 404),
        (foreign_role.id, 404),
        (deleted_id, 404),
        (999999, 404),
        (inactive_id, 409),
    ):
        response = await client.patch(
            member_url(member), headers=owner, json={"role_id": role_id}
        )
        assert response.status_code == expected

    await reload(db_session, member)
    assert member.role_id == original_role_id


async def test_only_members_of_the_organization_can_be_changed(
    client, rbac
):

    _, owner = await rbac.member("organization_owner")
    foreign, _ = await rbac.member("gate_staff", rbac.other_org)
    role = await rbac.get_role("gate_staff", rbac.org)
    body = {"role_id": role.id}

    # Through their own organization: no access there.
    response = await client.patch(
        member_url(foreign), headers=owner, json=body
    )
    assert response.status_code == 403

    # Through the owner's organization: not a member.
    response = await client.patch(
        f"/api/v1/organizations/{rbac.org.id}"
        f"/members/{foreign.user_id}/role",
        headers=owner,
        json=body,
    )
    assert response.status_code == 404


async def test_role_changes_need_permission(client, rbac):

    member, _ = await rbac.member("gate_staff")
    _, manager = await rbac.member("event_manager")
    url = member_url(member)
    body = {"role_id": member.role_id}

    responses = [
        await client.post(url, headers=manager, json=body),
        await client.patch(url, headers=manager, json=body),
        await client.delete(url, headers=manager),
    ]

    assert [r.status_code for r in responses] == [403, 403, 403]


async def test_delegate_cannot_escalate(client, db_session, rbac):

    owner_membership, owner = await rbac.member("organization_owner")
    await rbac.member("organization_owner", name="second_owner")
    delegate, headers = await rbac.member("gate_staff", name="delegate")

    role_id = await rbac.create_role(
        owner,
        "role_admin",
        ["roles.view", "roles.manage", "tickets.view", "tickets.scan"],
    )
    await client.patch(
        member_url(delegate), headers=owner, json={"role_id": role_id}
    )

    owner_role = await rbac.get_role("organization_owner", rbac.org)
    gate_role = await rbac.get_role("gate_staff", rbac.org)
    other, _ = await rbac.member("gate_staff", name="other")

    denied = [
        # Promote themselves, or someone else.
        await client.patch(
            member_url(delegate), headers=headers,
            json={"role_id": owner_role.id},
        ),
        await client.patch(
            member_url(other), headers=headers,
            json={"role_id": owner_role.id},
        ),
        # Demote or remove someone with more permissions.
        await client.patch(
            member_url(owner_membership), headers=headers,
            json={"role_id": gate_role.id},
        ),
        await client.delete(member_url(owner_membership), headers=headers),
    ]

    assert [r.status_code for r in denied] == [403] * 4
    assert len(await rbac.audit_logs("rbac.escalation_denied")) == 4

    # Within their own permissions they can manage others.
    response = await client.patch(
        member_url(other), headers=headers, json={"role_id": role_id}
    )
    assert response.status_code == 200


async def test_last_active_owner_is_protected(client, db_session, rbac):

    first, owner = await rbac.member("organization_owner")
    admin = await rbac.platform_admin()
    gate_role = await rbac.get_role("gate_staff", rbac.org)
    body = {"role_id": gate_role.id}

    async def removal_statuses(headers):
        return [
            (await client.patch(
                member_url(first), headers=headers, json=body
            )).status_code,
            (await client.delete(
                member_url(first), headers=headers
            )).status_code,
        ]

    assert await removal_statuses(owner) == [409, 409]
    assert await removal_statuses(admin) == [409, 409]

    # An owner of another organization does not count.
    await rbac.member("organization_owner", rbac.other_org, name="foreign")
    assert await removal_statuses(owner) == [409, 409]

    # Neither does one who can't log in.
    second, _ = await rbac.member("organization_owner", name="second")
    await db_session.execute(
        update(User).where(User.id == second.user_id).values(is_active=False)
    )
    await db_session.commit()
    assert await removal_statuses(owner) == [409, 409]

    await db_session.execute(
        update(User).where(User.id == second.user_id).values(is_active=True)
    )
    await db_session.commit()

    response = await client.patch(
        member_url(first), headers=owner, json=body
    )
    assert response.status_code == 200


async def test_inactive_user_cannot_be_assigned(client, db_session, rbac):

    _, owner = await rbac.member("organization_owner")
    member, _ = await rbac.member("gate_staff")

    await client.delete(member_url(member), headers=owner)
    await db_session.execute(
        update(User).where(User.id == member.user_id).values(is_active=False)
    )
    await db_session.commit()

    response = await client.post(
        member_url(member), headers=owner, json={"role_id": member.role_id}
    )

    assert response.status_code == 409


@pytest.mark.parametrize("role_code", ["platform_admin", "gate_staff"])
async def test_database_rejects_membership_with_a_foreign_role(
    db_session, rbac, role_code
):

    user_id, _ = await rbac.login_as("user")
    role = await rbac.get_role(
        role_code,
        rbac.other_org if role_code == "gate_staff" else None,
    )

    db_session.add(
        OrganizationMember(
            organization_id=rbac.org.id,
            user_id=user_id,
            role_id=role.id,
        )
    )

    with pytest.raises(IntegrityError, match="role_same_organization"):
        await db_session.flush()

    await db_session.rollback()


async def test_helpers_for_the_organizations_module(db_session, rbac):

    owner, _ = await rbac.member("organization_owner")
    outsider_id, _ = await rbac.login_as("outsider")
    gate_role = await rbac.get_role("gate_staff", rbac.org)
    organization_id = rbac.org.id

    role = await MemberRoleService.get_role_for_new_member(
        db_session, organization_id, gate_role.id, Actor(owner.user_id)
    )
    assert role.id == gate_role.id

    with pytest.raises(HTTPException) as error:
        await MemberRoleService.get_role_for_new_member(
            db_session, organization_id, gate_role.id, Actor(outsider_id)
        )
    assert error.value.status_code == 403

    with pytest.raises(HTTPException) as error:
        await MemberRoleService.ensure_other_owner(
            db_session, organization_id, owner.user_id
        )
    assert error.value.status_code == 409


# --------------------------------------------------
# GLOBAL ROLES
# --------------------------------------------------

async def test_global_role_lifecycle(client, db_session, rbac):

    admin_id, admin = await rbac.global_user("platform_admin", "admin")
    user_id, headers = await rbac.login_as("user")
    viewer = await rbac.global_role("viewer", ["users.view"])
    auditor = await rbac.global_role("auditor", ["payments.view"])

    async def can_view_users():
        response = await client.get("/api/v1/admin/users", headers=headers)
        return response.status_code == 200

    response = await client.get("/api/v1/admin/roles", headers=admin)
    assert {role["code"] for role in response.json()} == {
        "platform_admin", "viewer", "auditor",
    }

    response = await client.post(
        admin_url(user_id), headers=admin, json={"role_id": viewer.id}
    )
    assert response.status_code == 201
    assert response.json()["role_code"] == "viewer"
    assert await can_view_users()

    response = await client.post(
        admin_url(user_id), headers=admin, json={"role_id": viewer.id}
    )
    assert response.status_code == 409

    response = await client.patch(
        admin_url(user_id, viewer),
        headers=admin,
        json={"role_id": auditor.id},
    )
    assert response.status_code == 200
    assert response.json()["role_code"] == "auditor"
    assert not await can_view_users()

    # The old assignment is kept as inactive.
    response = await client.get(admin_url(user_id), headers=admin)
    assert {r["role_code"]: r["is_active"] for r in response.json()} == {
        "viewer": False,
        "auditor": True,
    }

    url = admin_url(user_id, auditor)
    assert (await client.delete(url, headers=admin)).status_code == 204
    assert (await client.delete(url, headers=admin)).status_code == 404

    # Assigning again reuses the row.
    response = await client.post(
        admin_url(user_id), headers=admin, json={"role_id": auditor.id}
    )
    assert response.status_code == 201

    rows = await db_session.scalar(
        select(func.count())
        .select_from(UserRole)
        .where(UserRole.user_id == user_id)
    )
    assert rows == 2

    assert len(await rbac.audit_logs("global_role.assigned")) == 2
    assert len(await rbac.audit_logs("global_role.deactivated")) == 1
    [changed] = await rbac.audit_logs("global_role.changed")
    assert changed.user_id == admin_id
    assert changed.old_values["role_code"] == "viewer"
    assert changed.new_values["role_code"] == "auditor"


async def test_unsuitable_global_assignments(client, db_session, rbac):

    admin = await rbac.platform_admin()
    user_id, _ = await rbac.login_as("user")
    organization_role = await rbac.get_role("organization_owner", rbac.org)
    viewer = await rbac.global_role("viewer", ["users.view"])

    async def assign(target_id, role_id):
        response = await client.post(
            admin_url(target_id), headers=admin, json={"role_id": role_id}
        )
        return response.status_code

    assert await assign(user_id, organization_role.id) == 404
    assert await assign(999999, viewer.id) == 404

    await db_session.execute(
        update(User).where(User.id == user_id).values(is_active=False)
    )
    await db_session.commit()
    assert await assign(user_id, viewer.id) == 404

    await db_session.execute(
        update(User).where(User.id == user_id).values(is_active=True)
    )
    viewer.is_active = False
    await db_session.commit()
    assert await assign(user_id, viewer.id) == 409


async def test_organization_owner_cannot_manage_global_roles(client, rbac):

    membership, owner = await rbac.member("organization_owner")
    role = await rbac.get_role("platform_admin")
    body = {"role_id": role.id}

    responses = [
        await client.get("/api/v1/admin/roles", headers=owner),
        await client.get(admin_url(membership.user_id), headers=owner),
        await client.post(
            admin_url(membership.user_id), headers=owner, json=body
        ),
        await client.patch(
            admin_url(membership.user_id, role), headers=owner, json=body
        ),
        await client.delete(
            admin_url(membership.user_id, role), headers=owner
        ),
    ]

    assert [r.status_code for r in responses] == [403] * 5


async def test_limited_global_manager_cannot_escalate(client, rbac):

    admin_id, _ = await rbac.global_user("platform_admin", "admin")
    await rbac.global_user("platform_admin", "admin2")
    manager_role = await rbac.global_role(
        "role_manager", ["roles.view", "roles.manage"]
    )
    user_id, headers = await rbac.global_user("role_manager", "manager")
    admin_role = await rbac.get_role("platform_admin")

    # Nor can they make someone owner of an organization.
    member, _ = await rbac.member("gate_staff")
    owner_role = await rbac.get_role("organization_owner", rbac.org)

    responses = [
        await client.post(
            admin_url(user_id), headers=headers,
            json={"role_id": admin_role.id},
        ),
        await client.patch(
            admin_url(user_id, manager_role), headers=headers,
            json={"role_id": admin_role.id},
        ),
        await client.delete(
            admin_url(admin_id, admin_role), headers=headers
        ),
        await client.patch(
            member_url(member), headers=headers,
            json={"role_id": owner_role.id},
        ),
    ]

    assert [r.status_code for r in responses] == [403] * 4
    assert len(await rbac.audit_logs("rbac.escalation_denied")) == 4


async def test_platform_admin_can_appoint_an_owner(client, rbac):

    admin = await rbac.platform_admin()
    member, _ = await rbac.member("gate_staff")
    owner_role = await rbac.get_role("organization_owner", rbac.org)

    response = await client.patch(
        member_url(member), headers=admin, json={"role_id": owner_role.id}
    )

    assert response.status_code == 200


async def test_last_platform_admin_is_protected(client, rbac):

    admin_id, admin = await rbac.global_user("platform_admin", "admin")
    role = await rbac.get_role("platform_admin")
    viewer = await rbac.global_role("viewer", ["users.view"])
    url = admin_url(admin_id, role)

    response = await client.delete(url, headers=admin)
    assert response.status_code == 409

    response = await client.patch(
        url, headers=admin, json={"role_id": viewer.id}
    )
    assert response.status_code == 409

    await rbac.global_user("platform_admin", "second")

    response = await client.delete(url, headers=admin)
    assert response.status_code == 204

    response = await client.get("/api/v1/admin/roles", headers=admin)
    assert response.status_code == 403


async def test_bootstrap_only_appoints_the_first_admin(db_session, rbac):

    first_id, _ = await rbac.login_as("first")
    second_id, _ = await rbac.login_as("second")

    await GlobalRoleService.bootstrap_platform_admin(db_session, first_id)

    [entry] = await rbac.audit_logs("global_role.assigned")
    assert entry.user_id is None
    assert entry.new_values["user_id"] == first_id

    with pytest.raises(HTTPException) as error:
        await GlobalRoleService.bootstrap_platform_admin(
            db_session, second_id
        )
    assert error.value.status_code == 409

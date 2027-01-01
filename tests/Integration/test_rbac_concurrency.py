"""
Parallel changes against PostgreSQL, with one session per request.

Each test first holds a lock that the requests need, and waits until
PostgreSQL reports them as blocked. The requests therefore really
overlap, instead of happening to run one after the other.
"""

import asyncio
from contextlib import asynccontextmanager

from sqlalchemy import func, select, text, update

from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user_role import UserRole

from tests.conftest import TestingSessionLocal
from tests.Integration.conftest import roles_url
from tests.Integration.test_rbac_assignments import admin_url, member_url


async def wait_until_blocked(count):

    async with TestingSessionLocal() as db:
        for _ in range(200):
            blocked = await db.scalar(
                text("""
                    SELECT count(*) FROM pg_stat_activity
                    WHERE datname = current_database()
                      AND wait_event_type = 'Lock'
                """)
            )
            # Statistics are otherwise cached for the transaction.
            await db.rollback()

            if blocked >= count:
                return

            await asyncio.sleep(0.02)

    raise AssertionError(f"Expected {count} requests to wait for a lock")


@asynccontextmanager
async def holding(*statements):
    """Run locking statements and commit them at the end of the block."""

    async with TestingSessionLocal() as db:
        for statement in statements:
            await db.execute(statement)
        yield
        await db.commit()


async def run_overlapping(lock, *requests):
    """
    Start the requests behind a lock, release it, return statuses.

    lock is a statement, or a list of statements to run together.
    """

    async with holding(*(lock if isinstance(lock, list) else [lock])):
        tasks = [asyncio.create_task(request) for request in requests]
        await wait_until_blocked(len(tasks))

    responses = await asyncio.wait_for(asyncio.gather(*tasks), timeout=20)

    return [response.status_code for response in responses]


def organization_lock(organization):
    return (
        select(Organization.id)
        .where(Organization.id == organization.id)
        .with_for_update(key_share=True)
    )


GLOBAL_ROLE_LOCK = (
    select(Role.id)
    .where(Role.organization_id.is_(None))
    .order_by(Role.id)
    .with_for_update(key_share=True)
)


async def test_two_owners_cannot_remove_each_other(
    client, db_session, rbac
):

    first, first_headers = await rbac.member("organization_owner")
    second, second_headers = await rbac.member(
        "organization_owner", name="second"
    )
    gate_role = await rbac.get_role("gate_staff", rbac.org)

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        client.patch(
            member_url(second),
            headers=first_headers,
            json={"role_id": gate_role.id},
        ),
        client.delete(member_url(first), headers=second_headers),
    )

    # The loser lost their own permission while waiting.
    assert sorted(statuses) in ([200, 403], [204, 403])

    owners = await db_session.scalar(
        select(func.count())
        .select_from(OrganizationMember)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(
            OrganizationMember.organization_id == rbac.org.id,
            OrganizationMember.is_active.is_(True),
            Role.code == "organization_owner",
        )
    )
    assert owners == 1


async def test_two_owners_cannot_both_be_removed_by_an_admin(client, rbac):

    first, _ = await rbac.member("organization_owner")
    second, _ = await rbac.member("organization_owner", name="second")
    admin = await rbac.platform_admin()

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        client.delete(member_url(first), headers=admin),
        client.delete(member_url(second), headers=admin),
    )

    assert sorted(statuses) == [204, 409]


async def test_parallel_role_changes_of_one_member(
    client, db_session, rbac
):

    _, owner = await rbac.member("organization_owner")
    member, _ = await rbac.member("gate_staff")
    roles = [
        await rbac.get_role(code, rbac.org)
        for code in ("event_manager", "finance_staff")
    ]

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        *(
            client.patch(
                member_url(member),
                headers=owner,
                json={"role_id": role.id},
            )
            for role in roles
        ),
    )
    assert statuses == [200, 200]

    # The audit trail forms one chain that ends at the stored role.
    first, second = await rbac.audit_logs("member_role.changed")
    await db_session.refresh(member)

    assert first.old_values["role_code"] == "gate_staff"
    assert second.old_values["role_id"] == first.new_values["role_id"]
    assert second.new_values["role_id"] == member.role_id


async def test_parallel_assignment_of_one_member(client, rbac):

    _, owner = await rbac.member("organization_owner")
    member, _ = await rbac.member("gate_staff")
    await client.delete(member_url(member), headers=owner)

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        *(
            client.post(
                member_url(member),
                headers=owner,
                json={"role_id": member.role_id},
            )
            for _ in range(2)
        ),
    )

    assert sorted(statuses) == [200, 409]


async def test_parallel_creation_of_one_role(client, rbac):

    _, owner = await rbac.member("organization_owner")

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        *(
            client.post(
                roles_url(rbac.org),
                headers=owner,
                json={"name": "Same", "code": "same"},
            )
            for _ in range(2)
        ),
    )

    assert sorted(statuses) == [201, 409]


async def test_parallel_permission_replacement(client, rbac):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", ["events.view"])

    sets = [
        {"events.view", "events.create", "bookings.view"},
        {"bookings.view", "tickets.view"},
    ]

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        *(rbac.set_permissions(owner, role_id, codes) for codes in sets),
    )

    assert statuses == [200, 200]

    # One of the two sets, never a mixture.
    assert await rbac.get_permissions(owner, role_id) in sets


async def test_role_deactivation_during_assignment(
    client, db_session, rbac
):

    _, owner = await rbac.member("organization_owner")
    member, _ = await rbac.member("gate_staff")
    role_id = await rbac.create_role(owner, "custom", ["events.view"])

    statuses = await run_overlapping(
        organization_lock(rbac.org),
        client.patch(
            member_url(member), headers=owner, json={"role_id": role_id}
        ),
        client.delete(f"{roles_url(rbac.org)}/{role_id}", headers=owner),
    )

    # Whoever comes first wins, and the other one is refused.
    assert statuses in ([200, 409], [409, 204])

    await db_session.refresh(member)
    role = await db_session.get(Role, role_id, populate_existing=True)
    assert role.is_active == (member.role_id == role_id)


async def test_permission_deactivation_during_assignment(
    client, db_session, rbac
):

    _, owner = await rbac.member("organization_owner")
    role_id = await rbac.create_role(owner, "custom", [])
    permission_id = rbac.permission_ids["events.view"]

    # The permission is being deactivated, but that isn't committed yet.
    statuses = await run_overlapping(
        update(Permission)
        .where(Permission.id == permission_id)
        .values(is_active=False),
        rbac.set_permissions(owner, role_id, ["events.view"]),
    )

    assert statuses == [400]
    assert await db_session.scalar(
        select(func.count())
        .select_from(RolePermission)
        .where(RolePermission.role_id == role_id)
    ) == 0


async def test_parallel_duplicate_global_assignment(
    client, db_session, rbac
):

    admin = await rbac.platform_admin()
    user_id, _ = await rbac.login_as("user")
    viewer = await rbac.global_role("viewer", ["users.view"])

    statuses = await run_overlapping(
        GLOBAL_ROLE_LOCK,
        *(
            client.post(
                admin_url(user_id),
                headers=admin,
                json={"role_id": viewer.id},
            )
            for _ in range(2)
        ),
    )

    assert sorted(statuses) == [201, 409]


async def test_platform_admins_cannot_all_resign(client, db_session, rbac):

    role = await rbac.get_role("platform_admin")
    first_id, first = await rbac.global_user("platform_admin", "first")
    second_id, second = await rbac.global_user("platform_admin", "second")

    statuses = await run_overlapping(
        GLOBAL_ROLE_LOCK,
        client.delete(admin_url(first_id, role), headers=first),
        client.delete(admin_url(second_id, role), headers=second),
    )

    assert sorted(statuses) == [204, 409]
    assert await db_session.scalar(
        select(func.count())
        .select_from(UserRole)
        .where(UserRole.is_active.is_(True))
    ) == 1


async def test_actor_demoted_while_waiting_is_refused(client, rbac):

    actor, headers = await rbac.member("organization_owner")
    role_id = await rbac.create_role(headers, "empty", [])
    member, _ = await rbac.member("event_manager")
    manager = await rbac.get_role("event_manager", rbac.org)

    # They still hold everything in both roles, but not roles.manage.
    statuses = await run_overlapping(
        [
            organization_lock(rbac.org),
            update(OrganizationMember)
            .where(OrganizationMember.id == actor.id)
            .values(role_id=manager.id),
        ],
        client.patch(
            member_url(member), headers=headers, json={"role_id": role_id}
        ),
    )

    assert statuses == [403]


async def test_admin_removed_while_waiting_is_refused(client, rbac):

    admin_id, admin = await rbac.global_user("platform_admin", "admin")
    user_id, _ = await rbac.login_as("user")
    empty = await rbac.global_role("empty", [])

    statuses = await run_overlapping(
        [
            GLOBAL_ROLE_LOCK,
            update(UserRole)
            .where(UserRole.user_id == admin_id)
            .values(is_active=False),
        ],
        client.post(
            admin_url(user_id), headers=admin, json={"role_id": empty.id}
        ),
    )

    assert statuses == [403]

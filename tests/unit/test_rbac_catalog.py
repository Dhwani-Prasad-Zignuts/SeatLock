import pytest

from app.core.rbac_catalog import (
    ASSIGNABLE_PERMISSION_CODES,
    CROSS_ORGANIZATION_PERMISSION_CODES,
    GLOBAL_ROLES,
    ORGANIZATION_PERMISSION_CODES,
    ORGANIZATION_ROLES,
    PERMISSION_POLICY,
)
from app.dependencies import require_global_permission, require_permission


def test_default_roles_only_use_suitable_permissions():

    for role in GLOBAL_ROLES.values():
        assert set(role.permissions) <= PERMISSION_POLICY.keys()

    for role in ORGANIZATION_ROLES.values():
        assert set(role.permissions) <= ORGANIZATION_PERMISSION_CODES


def test_platform_permissions_are_not_assignable():

    platform_only = {
        "users.view",
        "users.manage",
        "organizations.approve",
        "events.approve",
    }

    assert PERMISSION_POLICY.keys() - ORGANIZATION_PERMISSION_CODES == (
        platform_only
    )
    assert not platform_only & ASSIGNABLE_PERMISSION_CODES


def test_operational_permissions_do_not_cross_organizations():

    assert not CROSS_ORGANIZATION_PERMISSION_CODES & {
        "events.update",
        "events.delete",
        "bookings.manage",
        "tickets.scan",
        "gates.manage",
    }


@pytest.mark.parametrize("code", ["events.updat", "users.view"])
def test_route_with_unsuitable_organization_permission_fails_early(code):

    with pytest.raises(ValueError):
        require_permission(code)


def test_route_with_unknown_global_permission_fails_early():

    with pytest.raises(ValueError):
        require_global_permission("users.veiw")

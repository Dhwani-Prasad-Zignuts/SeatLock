"""
The permission catalog and the default roles.

This file is the single source of truth for what each permission may be
used for. The database stores which permissions exist and which roles hold
them; the scope policy lives here, so changing it requires a code review.

Anything missing from this catalog is denied everywhere.
"""

from dataclasses import dataclass
from enum import Enum


class PermissionScope(str, Enum):
    # Platform administration only. Never usable through an organization role.
    GLOBAL = "global"

    # Usable through an organization role, inside that organization.
    ORGANIZATION = "organization"


@dataclass(frozen=True)
class PermissionDefinition:
    code: str
    description: str
    scope: PermissionScope = PermissionScope.ORGANIZATION

    # Whether organization administrators may add it to custom roles.
    # Organization permissions that are not assignable stay reserved
    # for the system roles.
    assignable: bool = True

    # Whether holding it through a global role gives access to every
    # organization. Without this, a global role is not enough and the
    # user must be a member of the organization.
    cross_organization: bool = False


def _global(
    code: str,
    description: str,
    cross_organization: bool = False,
) -> PermissionDefinition:

    return PermissionDefinition(
        code,
        description,
        scope=PermissionScope.GLOBAL,
        assignable=False,
        cross_organization=cross_organization,
    )


_org = PermissionDefinition


MODULES: dict[str, str] = {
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


PERMISSIONS: dict[str, list[PermissionDefinition]] = {
    "users": [
        _global("users.view", "View users"),
        _global("users.manage", "Manage users"),
    ],
    "organizations": [
        _org(
            "organizations.view",
            "View organizations",
            cross_organization=True,
        ),
        _org(
            "organizations.manage",
            "Manage organizations",
            assignable=False,
            cross_organization=True,
        ),
        _global(
            "organizations.approve",
            "Approve organizations",
            cross_organization=True,
        ),
    ],
    "roles": [
        _org(
            "roles.view",
            "View roles and permissions",
            cross_organization=True,
        ),
        _org(
            "roles.manage",
            "Manage roles and permission assignments",
            cross_organization=True,
        ),
    ],
    "events": [
        _org("events.view", "View events", cross_organization=True),
        _org("events.create", "Create events"),
        _org("events.update", "Update events"),
        _org("events.delete", "Delete events"),
        _global("events.approve", "Approve events", cross_organization=True),
        _org("events.publish", "Publish events", cross_organization=True),
    ],
    "ticket_types": [
        _org("ticket_types.view", "View ticket types"),
        _org("ticket_types.manage", "Manage ticket types"),
    ],
    "bookings": [
        _org("bookings.view", "View bookings"),
        _org("bookings.manage", "Manage bookings"),
        _org("bookings.cancel", "Cancel bookings"),
    ],
    "payments": [
        _org("payments.view", "View payments", cross_organization=True),
    ],
    "refunds": [
        _org("refunds.view", "View refunds", cross_organization=True),
        _org("refunds.manage", "Manage refunds", cross_organization=True),
    ],
    "tickets": [
        _org("tickets.view", "View tickets"),
        _org("tickets.manage", "Manage tickets"),
    ],
    "entry": [
        _org("tickets.scan", "Scan and verify tickets"),
        _org("gates.manage", "Manage event gates and devices"),
    ],
    "support": [
        _org("support.view", "View support tickets", cross_organization=True),
        _org(
            "support.manage",
            "Manage support tickets",
            cross_organization=True,
        ),
    ],
}


PERMISSION_POLICY: dict[str, PermissionDefinition] = {
    definition.code: definition
    for definitions in PERMISSIONS.values()
    for definition in definitions
}

ORGANIZATION_PERMISSION_CODES = frozenset(
    code
    for code, definition in PERMISSION_POLICY.items()
    if definition.scope is PermissionScope.ORGANIZATION
)

ASSIGNABLE_PERMISSION_CODES = frozenset(
    code
    for code in ORGANIZATION_PERMISSION_CODES
    if PERMISSION_POLICY[code].assignable
)

CROSS_ORGANIZATION_PERMISSION_CODES = frozenset(
    code
    for code, definition in PERMISSION_POLICY.items()
    if definition.cross_organization
)


# --------------------------------------------------
# DEFAULT ROLES
# --------------------------------------------------

PLATFORM_ADMIN_ROLE = "platform_admin"
ORGANIZATION_OWNER_ROLE = "organization_owner"


@dataclass(frozen=True)
class RoleDefinition:
    name: str
    description: str
    permissions: tuple[str, ...]


GLOBAL_ROLES: dict[str, RoleDefinition] = {
    PLATFORM_ADMIN_ROLE: RoleDefinition(
        name="Platform Admin",
        description="Full platform administration access.",
        permissions=(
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
        ),
    ),
}


# Created separately for every organization.
ORGANIZATION_ROLES: dict[str, RoleDefinition] = {
    ORGANIZATION_OWNER_ROLE: RoleDefinition(
        name="Organization Owner",
        description="Full operational access to their organization.",
        permissions=(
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
        ),
    ),
    "event_manager": RoleDefinition(
        name="Event Manager",
        description="Manages events and ticket types.",
        permissions=(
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
        ),
    ),
    "finance_staff": RoleDefinition(
        name="Finance Staff",
        description="Manages payment and refund operations.",
        permissions=(
            "bookings.view",
            "payments.view",
            "refunds.view",
            "refunds.manage",
        ),
    ),
    "gate_staff": RoleDefinition(
        name="Gate Staff",
        description="Verifies tickets at event gates.",
        permissions=(
            "tickets.view",
            "tickets.scan",
        ),
    ),
    "support_agent": RoleDefinition(
        name="Support Agent",
        description="Handles organization support tickets.",
        permissions=(
            "support.view",
            "support.manage",
            "bookings.view",
            "tickets.view",
        ),
    ),
}

# Custom roles may not use these codes. Otherwise a custom role could
# pose as, or block the creation of, a system role.
RESERVED_ROLE_CODES = frozenset(GLOBAL_ROLES) | frozenset(ORGANIZATION_ROLES)

"""enforce same organization member roles

Revision ID: de07cff7e4c6
Revises: cf1085ecbc70
Create Date: 2027-01-01 13:23:50.535282

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'de07cff7e4c6'
down_revision: Union[str, Sequence[str], None] = 'cf1085ecbc70'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema.

    Fails, changing nothing, if a member already has a role of another
    organization. Find such rows with:

    SELECT m.id FROM organization_members m JOIN roles r ON r.id = m.role_id
    WHERE r.organization_id IS DISTINCT FROM m.organization_id;
    """

    # The foreign key needs the unique constraint to exist first.
    op.create_unique_constraint(
        'uq_roles_id_organization',
        'roles',
        ['id', 'organization_id'],
    )
    op.create_foreign_key(
        'fk_organization_members_role_same_organization',
        'organization_members',
        'roles',
        ['role_id', 'organization_id'],
        ['id', 'organization_id'],
        ondelete='RESTRICT',
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        'fk_organization_members_role_same_organization',
        'organization_members',
        type_='foreignkey',
    )
    op.drop_constraint('uq_roles_id_organization', 'roles', type_='unique')

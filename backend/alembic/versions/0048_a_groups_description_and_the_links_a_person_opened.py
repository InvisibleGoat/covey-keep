"""a group's description, and the group links a person opened

Revision ID: 0048
Revises: 0047
Create Date: 2027-01-01

Phase CK-119.2 - look first, then join (Steven's words of 2027-01-01).
EXPAND-ONLY: one nullable column with a CHECK, and one new table. Nothing is
backfilled: no group has a description until someone who runs it writes one.

groups.description   text NULL
    What the group is, in the words of the people who run it. NULL is none; a
    blank one is refused, never stored.
    CHECK ck_groups_description_length: not blank, at most 500 characters.

group_link_openings
    That a signed-in person opened a group's link, or signed in from it, so
    Groups can show them the group and let them ask to join, whichever browser
    they finish in. NEVER THE TOKEN, which is stored nowhere: the link's id and
    the person's. One row a person and a link. It goes when they ask to join,
    say Not now, delete their account, or the link's own row is reaped
    (link_id ON DELETE CASCADE). person_id has no delete rule: nothing cascades
    from a person.

SAFE UNDER THE RENDER PRE-DEPLOY ORDERING. The CK-119.1 instance serving while
this runs names neither the column nor the table. It reaps links with a plain
DELETE, which the cascade serves.

THE DOWNGRADE drops both, every description and every opening with them.

DATA-HANDLING: words about a group; and, for at most the link's seven days and
the reaper's grace, which group link a person opened. Nothing logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0048'
down_revision: Union[str, Sequence[str], None] = '0047'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('groups', sa.Column('description', sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f('ck_groups_description_length'),
        'groups',
        "description IS NULL OR (btrim(description) <> '' AND char_length(description) <= 500)",
    )
    op.create_table(
        'group_link_openings',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('link_id', sa.Uuid(), nullable=False),
        sa.Column('person_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(
            ['link_id'], ['group_links.id'], name=op.f('fk_group_link_openings_link_id'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['person_id'], ['people.id'], name=op.f('fk_group_link_openings_person_id')
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_group_link_openings')),
    )
    op.create_index(
        'uq_group_link_openings_link_id_person_id', 'group_link_openings', ['link_id', 'person_id'], unique=True
    )
    op.create_index(
        op.f('ix_group_link_openings_person_id'), 'group_link_openings', ['person_id'], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('group_link_openings')
    op.drop_constraint(op.f('ck_groups_description_length'), 'groups', type_='check')
    op.drop_column('groups', 'description')

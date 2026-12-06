"""account_invitations, and the group link's id on a sign-in record

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-05

CK-111 (Steven's approval of 2026-12-05, Q1 answered (a); the launch plan's
row 11, the first account by a one-shot operator script, and 1.379.0, a
group's link is an invitation; database-schema decisions 58 and 59).

One new table, `account_invitations`: the first account's invitation. One
address the operator typed (through normalize_email), when it runs out, when
it was spent and when it was made - deliberately NO inviter (no person
exists to invite), NO IP and NO token (no email is sent). Written by
`scripts/invite_first_account.py` alone; read by sign-in as a third live
invitation; spent by the verify that makes the person. Ephemeral: reaped by
`expires_at` past PURGE_GRACE (services/retention.py). It references
nothing, and nothing references it.

One new column, `magic_link_tokens.group_link_id`: the id of the live group
link a new address arrived through - NEVER the token, which is never stored
anywhere. Nullable, NULL on every row before this and on every row that a
link did not admit; a foreign key to `group_links` ON DELETE SET NULL,
because the reaper takes links and a sign-in row whose link is gone simply
admits nobody. Indexed, so the reaper's delete of a link finds its sign-in
rows by the index rather than a scan.

THE DEPLOY'S WINDOW. The old instance serves while this runs; it names
neither the table nor the column, and an INSERT of a token row that leaves a
nullable column out is unchanged: nothing it serves changes.

THE DOWNGRADE drops the index, the column and the table, and every waiting
account invitation with it, which is what the old code, with no reader of
either, would have.

DATA-HANDLING: one address the operator typed, for at most seven days and
the reaper's grace after; one link id on a sign-in record, reaped with it.
Nothing logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0042'
down_revision: Union[str, Sequence[str], None] = '0041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('account_invitations',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('destination', sa.Text(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_account_invitations'))
    )
    op.add_column('magic_link_tokens', sa.Column('group_link_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f('fk_magic_link_tokens_group_link_id'),
        'magic_link_tokens',
        'group_links',
        ['group_link_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index(op.f('ix_magic_link_tokens_group_link_id'), 'magic_link_tokens', ['group_link_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_magic_link_tokens_group_link_id'), table_name='magic_link_tokens')
    op.drop_constraint(op.f('fk_magic_link_tokens_group_link_id'), 'magic_link_tokens', type_='foreignkey')
    op.drop_column('magic_link_tokens', 'group_link_id')
    op.drop_table('account_invitations')

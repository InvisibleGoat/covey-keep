"""account_deletion_requests: deleting an account takes a link from its email

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-04

CK-109 (Steven's approval of 2026-12-04; the launch inventory's row 4,
re-verification before deletion; the content-removal record section 5.1
item 2; database-schema decision 57).

One new table, `account_deletion_requests`: one asked-for deletion link. A
person's id, the SHA-256 hash of the link's token, and three times -
`expires_at` (an hour), `consumed_at` (set by the deletion that spent it)
and `created_at`. Deliberately NO address, NO IP and NO session: the
per-person rate limit counts rows, and the proof is the inbox. Ephemeral:
reaped by `expires_at` past PURGE_GRACE (services/retention.py), its
consumed row too.

`person_id` is indexed, as every per-person ephemeral table's is; the FK has
no delete rule (decision 15: nothing cascades from a person, and a person
row is never deleted). `token_hash` is unique.

THE DEPLOY'S WINDOW. The old instance serves while this runs, and names no
such table: nothing it serves changes.

THE DOWNGRADE drops the table and every waiting link with it, which is what
the old code, with no reader of the table, would have.

DATA-HANDLING: a person's id and a token's hash, for an hour and the
reaper's grace after it. Nothing logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0041'
down_revision: Union[str, Sequence[str], None] = '0040'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('account_deletion_requests',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('person_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['person_id'], ['people.id'], name=op.f('fk_account_deletion_requests_person_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_account_deletion_requests')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_account_deletion_requests_token_hash'))
    )
    op.create_index(op.f('ix_account_deletion_requests_person_id'), 'account_deletion_requests', ['person_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_account_deletion_requests_person_id'), table_name='account_deletion_requests')
    op.drop_table('account_deletion_requests')

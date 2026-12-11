"""media.backed_up_at: when a photo's backup was written

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-10

CK-114 (Steven's decision of 2026-12-10, WON 1.427.0; the kickoff approved
the same day, Q1 as drafted and Q2 (a); database-schema decision 60).

A backup of every photo's print-size (archival) layer, in a private bucket
the worker alone reaches, for CoveyKeep's own failures: written before the
photo goes `ready`, deleted with it. One new column says when it was written:
`media.backed_up_at`, timestamptz, nullable, no default.

- The worker's `ready` statement sets it, in the same guarded statement that
  moves the row to `ready` (the copy is written before it).
- The backup pass sets it for a photo that was ready before this migration,
  under the row's lock, after its copy is written.
- The statement that makes a row `destroyed` clears it: that routine deleted
  the copy first.

NOTHING IS BACKFILLED. Every row reads NULL after this migration, and on a
`ready` row NULL means "waiting for the backup pass" — so the worker copies
every photo ready before it, a batch at a time, from its idle polls. A stamp
written here would claim a copy no one had made.

THE DEPLOY'S WINDOW. The old API instance serves while this runs and never
reads the column; the old WORKER may still settle a photo `ready` in the
minute before its replacement takes over — with no copy and no stamp, which
is exactly the shape the new worker's backup pass copies. The new worker may
start before this has run: its claim names the column, fails as a missing
column, and retries at the idle interval, as for every migration (rule 2 of
app/worker.py).

THE DOWNGRADE drops the column, and with it the record of which photos have
a backup; the copies themselves stay in the bucket, and a later upgrade
reads every row NULL again, so the backup pass rewrites each copy in place.

DATA-HANDLING: a time, nothing personal; it rides no response body. Nothing
logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0043'
down_revision: Union[str, Sequence[str], None] = '0042'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('media', sa.Column('backed_up_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('media', 'backed_up_at')

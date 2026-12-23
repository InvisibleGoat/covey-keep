"""magic_link_tokens.code_hash and code_attempts: a sign-in code beside its link

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-22

CK-115 (Steven's approval of 2026-12-22, Q1 (a); the sign-in ergonomics record
section 1; database-schema decision 61).

Every sign-in email carries a link and a 6-digit code: one record, two ways to
use it, and only one of them works, once. Two new columns on the record:

- `code_hash`, text, nullable, no default: an HMAC-SHA256 under the session
  secret over the record's id and the code - never the code, and never a plain
  hash of it, which anyone holding the table would reverse in a second.
- `code_attempts`, integer, NOT NULL, server default 0: the tries taken at the
  code, five at most (api/auth.py::MAX_CODE_ATTEMPTS). Taken before the
  comparison and committed, so requests at once never get a sixth. The link
  never reads it: five wrong codes stop the code, not the link.

NOTHING IS BACKFILLED. A record made before this has no code (`code_hash`
NULL), and is refused as one that has run out; its link works as before.

THE DEPLOY'S WINDOW. The old API instance serves while this runs and goes on
making records that name neither column: one lands with no code and no tries,
and its link signs in on either instance.

THE DOWNGRADE drops both columns, and with them every code still waiting; the
links still work.

DATA-HANDLING: a keyed hash of a 6-digit code and a count of tries at it, on a
record that already holds the address and is reaped an hour after it runs out,
or goes with the account. Nothing logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0044'
down_revision: Union[str, Sequence[str], None] = '0043'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('magic_link_tokens', sa.Column('code_hash', sa.Text(), nullable=True))
    op.add_column(
        'magic_link_tokens',
        sa.Column('code_attempts', sa.Integer(), server_default=sa.text('0'), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('magic_link_tokens', 'code_attempts')
    op.drop_column('magic_link_tokens', 'code_hash')

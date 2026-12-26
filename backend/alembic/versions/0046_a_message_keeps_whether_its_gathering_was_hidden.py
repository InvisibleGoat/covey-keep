"""a message keeps whether its gathering was hidden, and when the timeline began

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-26

Phase CK-117 - the family chat is the timeline (decisions/2026-11-21-the-chat-
who-reads-it-and-what-it-keeps.md §14; decisions/2026-12-22-topics-and-the-
photo-calendar.md §1; database-schema decision 63). EXPAND-ONLY: a column and
a CHECK on `posts`, a column on `gatherings`, and one table of one row.

posts.hidden_when_sent   boolean NULL
    Whether the message's gathering was hidden from anyone as it was sent,
    written by the send under a lock on the gathering's row and never changed.
    NOTHING IS BACKFILLED: NULL is a message from before, or a line, and never
    shows in the group's chat from another place. Nobody was told those would,
    and nothing recorded which were hidden at the time.
    CHECK ck_posts_hidden_stamp_on_a_message: hidden_when_sent IS NULL OR kind = 'message'

gatherings.shown_again_at   timestamptz NULL
    When the gathering last stopped being hidden from someone; NULL if it
    never was. A message from before it was a link in the group's chat, so
    passing it there was not reading it.

chat_timeline   (id smallint PK, CHECK ck_chat_timeline_one_row: id = 1; starts_at timestamptz NOT NULL)
    One row, written here with this transaction's now(): the photos the
    group's chat shows are the ones published from then on. A table, because
    an instant in the code would be another database's, and a photo's row has
    no stamp to read as a message's has.

'message' in the CHECK is a label post_kind was CREATED with (0038), never one
added by ALTER TYPE, so the suite's one transaction may name it (the CK-71
Gotcha).

SAFE UNDER THE RENDER PRE-DEPLOY ORDERING. The CK-116 instance serving during
the pre-deploy window names none of the three: a message it writes has a NULL
stamp and stays in its gathering's chat alone, and a gathering it shows again
then has no instant, which only leaves a message counted as read that may not
have been. A rollback of the code alone reads and writes as before.

THE DOWNGRADE drops the three. The stamps go with it, so an upgrade after one
starts the timeline again from that moment.

DATA-HANDLING: a fact about a message and one about a gathering. No person, no
word, nothing logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0046'
down_revision: Union[str, Sequence[str], None] = '0045'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('posts', sa.Column('hidden_when_sent', sa.Boolean(), nullable=True))
    op.create_check_constraint(
        op.f('ck_posts_hidden_stamp_on_a_message'),
        'posts',
        "hidden_when_sent IS NULL OR kind = 'message'",
    )
    op.add_column(
        'gatherings', sa.Column('shown_again_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        'chat_timeline',
        sa.Column('id', sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('id = 1', name=op.f('ck_chat_timeline_one_row')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_chat_timeline')),
    )
    op.execute("INSERT INTO chat_timeline (id, starts_at) VALUES (1, now())")


def downgrade() -> None:
    """Downgrade schema - what the upgrade made, in reverse."""
    op.drop_table('chat_timeline')
    op.drop_column('gatherings', 'shown_again_at')
    op.drop_constraint(op.f('ck_posts_hidden_stamp_on_a_message'), 'posts', type_='check')
    op.drop_column('posts', 'hidden_when_sent')

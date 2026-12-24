"""a group's past messages opened to its members: when, and by whom

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-24

Phase CK-116 - past messages (decisions/2026-11-21-the-chat-who-reads-it-and-
what-it-keeps.md §3 as amended; decisions/2026-10-23-joining-a-group-and-co-
admins.md §6; database-schema decision 62). EXPAND-ONLY: two columns, a
foreign key and a CHECK on `groups`, and two labels on `post_kind`. Nothing is
backfilled: every group is closed, as every chat has been since CK-102.

groups.chat_history_opened_at             timestamptz NULL
groups.chat_history_opened_by_person_id   uuid NULL, FK -> people (no delete rule)
    The group's past messages are OPEN exactly while the stamp is set: every
    member reads the chat from its first message. NULL is closed, the default:
    a member reads from the day they joined. The stamp and the person ride no
    body; the group's body says only whether it is open.
    CHECK ck_groups_chat_history_both_or_neither:
        num_nonnulls(chat_history_opened_at, chat_history_opened_by_person_id) IN (0, 2)

post_kind gains 'chat_history_opened' and 'chat_history_closed'
    The line the chat writes itself at each change (api/groups.py).
    ALTER TYPE ... ADD VALUE IF NOT EXISTS, AND NOTHING ELSE IN `upgrade`
    NAMES EITHER: a label added this way cannot be used in the transaction
    that added it, and the suite migrates from 0001 in one transaction (the
    CK-71 Gotcha). The code compares them at runtime, and the verifier
    compares `kind::text`. No CHECK on `posts` changes: a line carries no
    body, which ck_posts_body_iff_message already says of every kind but a
    message.

SAFE UNDER THE RENDER PRE-DEPLOY ORDERING. The CK-115 instance serving during
the pre-deploy window names neither column and neither label, and no line of
either kind exists until the new instance writes one. An instance of that
code reading a chat that HOLDS one would fail on the label, so a rollback of
the code past this migration is a downgrade of the migration too.

THE DOWNGRADE deletes the lines first, with an INFO line counting them - an
older instance cannot read a chat that holds one - and drops what the upgrade
made, in reverse; every group reads closed again. It LEAVES THE LABELS:
PostgreSQL cannot remove an enum label, and the upgrade's IF NOT EXISTS makes
a round trip clean.

DATA-HANDLING: while a group's past messages are open, who opened them and
when. No address, nothing logged but one count.
"""
import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0045'
down_revision: Union[str, Sequence[str], None] = '0044'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The same logger alembic's own "Running upgrade" lines use, so the count
# lands in the deploy log beside them at INFO (the 0023/0038 pattern).
log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    """Upgrade schema."""
    # --- the two lines' labels, named nowhere else here ----------------------
    op.execute("ALTER TYPE post_kind ADD VALUE IF NOT EXISTS 'chat_history_opened'")
    op.execute("ALTER TYPE post_kind ADD VALUE IF NOT EXISTS 'chat_history_closed'")

    # --- the setting on groups, with its CHECK --------------------------------
    op.add_column(
        'groups', sa.Column('chat_history_opened_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        'groups', sa.Column('chat_history_opened_by_person_id', sa.Uuid(), nullable=True)
    )
    # No delete rule: nothing cascades from a person (decision 15).
    op.create_foreign_key(
        op.f('fk_groups_chat_history_opened_by_person_id'),
        'groups',
        'people',
        ['chat_history_opened_by_person_id'],
        ['id'],
    )
    op.create_check_constraint(
        op.f('ck_groups_chat_history_both_or_neither'),
        'groups',
        'num_nonnulls(chat_history_opened_at, chat_history_opened_by_person_id) IN (0, 2)',
    )


def downgrade() -> None:
    """Downgrade schema - the lines go, then what the upgrade made, in reverse; the labels stay."""
    bind = op.get_bind()
    lines = bind.execute(
        sa.text(
            "DELETE FROM posts WHERE kind::text IN ('chat_history_opened', 'chat_history_closed')"
        )
    ).rowcount
    # ASCII only: a Windows console under cp1252 raises on an em dash.
    log.info(
        "0045 downgrade deleted %d line(s) about past messages "
        "(0044's code cannot read a chat that holds one); every message kept",
        lines,
    )
    op.drop_constraint(op.f('ck_groups_chat_history_both_or_neither'), 'groups', type_='check')
    op.drop_constraint(
        op.f('fk_groups_chat_history_opened_by_person_id'), 'groups', type_='foreignkey'
    )
    op.drop_column('groups', 'chat_history_opened_by_person_id')
    op.drop_column('groups', 'chat_history_opened_at')
    # The two labels stay on post_kind: PostgreSQL cannot remove a label.

"""a photograph being or been destroyed keeps no file name, caption or tag

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-04

CK-108 (Steven's decision of 2026-12-03, WON 1.382.0, and their answer to the
kickoff's Q1 on 2026-12-04; database-schema decision 56).

From CK-108 on, the marking statement
(services/destruction.py::mark_for_destruction) clears a photograph's
`filename` and `caption` and deletes its `media_tags` rows in the transaction
that marks it `destroying` - Delete permanently and the 30-day sweep alike.
Until then a destroyed row kept its words (the bin record section 7.2), seen
by nobody. THE UPGRADE does the same, once, for every photograph already at
`destroying` or `destroyed`, so every deleted photograph is the same and the
verifier can say none keeps its words:

1.  `media_tags` rows of those photographs, deleted.
2.  `filename` and `caption` of those photographs, set to NULL.

Its INFO line gives two counts, the photographs whose file name or caption
was cleared and the tags deleted, and nothing else.

`status` is compared as text. Both labels came by ALTER TYPE ... ADD VALUE
at 0025, and such a label is unusable in a transaction that also added it,
which is what the suite's migration from 0001 is (the CK-71 Gotcha); a text
comparison reads the rows and never constructs the label.

THE DEPLOY'S WINDOW. The old instance serves while this runs. It shows a
destroyed photograph to nobody, so nothing it serves changes; a photograph
it marks in that window keeps its words until the verifier's line says so,
and is cleared by hand with this file's two statements.

THE DOWNGRADE RESTORES NOTHING, and says so: the words deleted are gone.

DATA-HANDLING: less is kept. Nothing is stored, sent or logged but the two
counts.
"""
import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0040'
down_revision: Union[str, Sequence[str], None] = '0039'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The same logger alembic's own "Running upgrade" lines use, so the counts
# land beside them in the pre-deploy's log.
log = logging.getLogger("alembic.runtime.migration")

# Text, never the enum: see the docstring.
BEING_OR_BEEN_DESTROYED = "status::text IN ('destroying', 'destroyed')"


def upgrade() -> None:
    bind = op.get_bind()
    tags = bind.execute(
        sa.text(f"DELETE FROM media_tags WHERE media_id IN (SELECT id FROM media WHERE {BEING_OR_BEEN_DESTROYED})")
    ).rowcount
    cleared = bind.execute(
        sa.text(
            f"UPDATE media SET filename = NULL, caption = NULL WHERE {BEING_OR_BEEN_DESTROYED} "
            "AND (filename IS NOT NULL OR caption IS NOT NULL)"
        )
    ).rowcount
    log.info(
        "0040 cleared the file name or caption of %d destroyed photograph(s) and deleted %d tag(s)",
        cleared,
        tags,
    )


def downgrade() -> None:
    log.info("0040 downgrade restores nothing: the words it deleted are gone")

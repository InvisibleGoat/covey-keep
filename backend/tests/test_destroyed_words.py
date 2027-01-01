"""Migration 0040 and the verifier's line on a destroyed photograph's words
(CK-108; Steven's decision of 2026-12-03, WON 1.382.0; database-schema
decision 56).

From CK-108 the marking statement clears a photograph's file name and caption
and deletes its tags in the transaction that marks it `destroying`
(test_destruction.py pins that, by Delete permanently and by the sweep). 0040
does the same once for every photograph already at `destroying` or
`destroyed`, with one INFO line of two counts, and its downgrade restores
nothing. The verifier gains one data line: no photograph on either rung
keeps a file name, a caption or a tag — green on a clean database and red on
each of its plants, run the way an operator runs it (the CK-57 shape).

`status` is compared as text in 0040: both labels came by ALTER TYPE … ADD
VALUE at 0025, and the suite migrates from 0001 in one transaction, where
such a label is unusable (the CK-71 Gotcha). The last test reads the source.
"""

import re
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, text

from app.models import Media, MediaStatus, MediaTag, PublicationState
from tests.test_chat_schema import _assert_green, _assert_red, _planted_many
from tests.test_group_membership import VERIFIER_TOTAL
from tests.test_media_reads import _cast, _photograph
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"
LABEL = "no photograph being or been destroyed keeps a file name, a caption or a tag"

# 501 at head 0039 (CK-104's fix-up); CK-108's one data line makes 502, the
# count every verifier pin in the suite read until CK-109's six made 508
# (tests/test_account_deletion_link.py).
assert VERIFIER_TOTAL == 501 + 1 + 6 + 8 + 5 + 7 + 7 + 10 + 47 + 7 == 599  # and CK-111's eight since, CK-114's five, CK-115's and CK-116's seven each


async def _words(db_session_factory, media_id: str) -> tuple:
    async with db_session_factory() as db:
        row = await db.get(Media, UUID(media_id))
        tags = sorted((await db.execute(select(MediaTag.tag).where(MediaTag.media_id == UUID(media_id)))).scalars())
        return (row.filename, row.caption, tags)


async def _with_words(db_session_factory, cast, media_id: str, filename, caption, tags) -> None:
    """Words written straight to the row, as a destroyed row held them before
    CK-108 — no route can give a destroyed row a word."""
    async with db_session_factory() as db:
        await db.execute(
            text("UPDATE media SET filename = :f, caption = :c WHERE id = :id"),
            {"f": filename, "c": caption, "id": UUID(media_id)},
        )
        for tag in tags:
            db.add(MediaTag(media_id=UUID(media_id), tag=tag, added_by_person_id=cast.uploader_person_id))
        await db.commit()


# --- the migration ----------------------------------------------------------------------


async def test_0040_clears_the_words_of_every_photograph_being_or_been_destroyed_and_no_other(
    client, capsys, db_session_factory, at_head_afterwards
):
    cast = await _cast(client, capsys, db_session_factory)
    destroyed = await _photograph(db_session_factory, cast, status=MediaStatus.DESTROYED, publication_state=PublicationState.LIVE)
    destroying = await _photograph(
        db_session_factory, cast, status=MediaStatus.DESTROYING, publication_state=PublicationState.LIVE
    )
    tags_only = await _photograph(db_session_factory, cast, status=MediaStatus.DESTROYED, publication_state=PublicationState.LIVE)
    ready = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    failed = await _photograph(db_session_factory, cast, status=MediaStatus.FAILED)
    await _with_words(db_session_factory, cast, destroyed, "IMG_1.HEIC", "Jenny at bat", ["jenny", "rounders"])
    await _with_words(db_session_factory, cast, destroying, None, "On the swing", ["swing"])
    await _with_words(db_session_factory, cast, tags_only, None, None, ["kept"])
    await _with_words(db_session_factory, cast, ready, "IMG_4.HEIC", "Still here", ["here"])
    await _with_words(db_session_factory, cast, failed, "IMG_5.HEIC", None, [])

    lines = await _migrate("downgrade", "0039", capsys)
    assert any(m.startswith("Running downgrade 0040 -> 0039") for m in lines), lines
    assert "0040 downgrade restores nothing: the words it deleted are gone" in lines, lines

    lines = await _migrate("upgrade", "head", capsys)
    assert any(m.startswith("Running upgrade 0039 -> 0040") for m in lines), lines
    # Two photographs had a file name or a caption; four tags across three.
    assert "0040 cleared the file name or caption of 2 destroyed photograph(s) and deleted 4 tag(s)" in lines, lines
    for media_id in (destroyed, destroying, tags_only):
        assert await _words(db_session_factory, media_id) == (None, None, [])
    assert await _words(db_session_factory, ready) == ("IMG_4.HEIC", "Still here", ["here"])
    assert await _words(db_session_factory, failed) == ("IMG_5.HEIC", None, [])
    # The rows themselves stay, with their rungs and their ids.
    async with db_session_factory() as db:
        assert (await db.get(Media, UUID(destroyed))).status is MediaStatus.DESTROYED
        assert (await db.get(Media, UUID(destroying))).status is MediaStatus.DESTROYING


async def test_0040s_info_line_counts_zero_where_nothing_held_a_word(db_session_factory, capsys, at_head_afterwards):
    await _migrate("downgrade", "0039", capsys)
    lines = await _migrate("upgrade", "head", capsys)
    assert "0040 cleared the file name or caption of 0 destroyed photograph(s) and deleted 0 tag(s)" in lines, lines


async def test_0040s_line_and_its_downgrades_carry_no_word(client, capsys, db_session_factory, at_head_afterwards):
    cast = await _cast(client, capsys, db_session_factory)
    destroyed = await _photograph(db_session_factory, cast, status=MediaStatus.DESTROYED, publication_state=PublicationState.LIVE)
    await _with_words(db_session_factory, cast, destroyed, "zucchini.heic", "zucchini caption", ["zucchini"])
    capsys.readouterr()
    lines = await _migrate("downgrade", "0039", capsys) + await _migrate("upgrade", "head", capsys)
    assert not any("zucchini" in line for line in lines), lines


def test_0040_compares_status_as_text_and_never_constructs_a_label_add_value_added():
    (path,) = VERSIONS.glob("0040_*.py")
    source = path.read_text(encoding="utf-8")
    code = re.sub(r'^"""[\s\S]*?"""', "", source)  # the module docstring is prose
    assert "BEING_OR_BEEN_DESTROYED = \"status::text IN ('destroying', 'destroyed')\"" in code
    assert not re.search(r"\bstatus\s*(=|IN|<>|!=)", code), "the enum compared: unsafe in the suite's one transaction"
    assert code.count("{BEING_OR_BEEN_DESTROYED}") == 2


# --- the verifier -----------------------------------------------------------------------


async def test_the_verifiers_words_line_passes_and_fails_on_each_plant(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    destroyed = await _photograph(db_session_factory, cast, status=MediaStatus.DESTROYED, publication_state=PublicationState.LIVE)
    destroying = await _photograph(
        db_session_factory, cast, status=MediaStatus.DESTROYING, publication_state=PublicationState.LIVE
    )
    ready = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    # A ready photograph's words are its own, and pass. Its gathering's two
    # counts are brought into step with it, as the worker's publish would.
    await _with_words(db_session_factory, cast, ready, "IMG_9.HEIC", "Still here", ["here"])
    async with db_session_factory() as db:
        await db.execute(
            text(
                "UPDATE gatherings g SET photo_count = 1, total_bytes = "
                "(SELECT sum(d.size_bytes) FROM media_derivatives d WHERE d.media_id = :m) WHERE g.id = :g"
            ),
            {"m": UUID(ready), "g": UUID(cast.gathering_id)},
        )
        await db.commit()
    out = _assert_green()
    assert any(row.startswith(f"PASS  {LABEL}") for row in out.splitlines()), out
    p = {"d": UUID(destroyed), "g": UUID(destroying), "u": cast.uploader_person_id}
    for plant, undo in (
        ("UPDATE media SET caption = 'planted' WHERE id = :g", "UPDATE media SET caption = NULL WHERE id = :g"),
        ("UPDATE media SET filename = 'planted.heic' WHERE id = :g", "UPDATE media SET filename = NULL WHERE id = :g"),
        ("UPDATE media SET caption = 'planted' WHERE id = :d", "UPDATE media SET caption = NULL WHERE id = :d"),
        ("UPDATE media SET filename = 'planted.heic' WHERE id = :d", "UPDATE media SET filename = NULL WHERE id = :d"),
        (
            "INSERT INTO media_tags (media_id, tag, added_by_person_id) VALUES (:d, 'planted', :u)",
            "DELETE FROM media_tags WHERE media_id = :d",
        ),
        (
            "INSERT INTO media_tags (media_id, tag, added_by_person_id) VALUES (:g, 'planted', :u)",
            "DELETE FROM media_tags WHERE media_id = :g",
        ),
    ):
        async with _planted_many(db_session_factory, plant, undo, p):
            out = _assert_red([LABEL])
    _assert_green()

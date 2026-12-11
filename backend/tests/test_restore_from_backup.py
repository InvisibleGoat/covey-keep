"""CK-114 — `scripts/restore_from_backup.py`, the restore (the kickoff's THE
DESIGN G; Q2 (a), a drill on the dev deploy after the push).

Run in a WORKER's Shell, because the worker alone holds the backup bucket's
key. `--check`, the default, changes nothing and reports counts and ids, never
a key or a URL. `--apply`, with `--media <id>` (repeatable) or
`--all-missing`, asks once for a `y`, then puts back each missing published
layer of a `ready` photo from its backup — the archival layer as the backup's
bytes, unchanged; the web and thumbnail layers rendered again from them
through the photographs' own path — and keeps the record true: each restored
layer's `size_bytes` and its gathering's `total_bytes` move by the difference,
in one transaction per photo, so the verifier's two count invariants hold. It
never touches `photo_count`, `status`, a publication state or a word, nor any
photo that is not `ready`. A photo whose backup is lost has its stamp cleared,
so the worker's backup pass copies it again: that is how a lost backup heals.

No network: the script's storage calls are stubbed at its own names over
test_worker.py's FakeStore buckets. The script is loaded from its file, as an
operator runs it, so each test fails on its own while it does not exist.
"""

import asyncio
import importlib.util
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import Select, func, select, update

from app import worker as worker_module
from app.models import Gathering, Media, MediaDerivative, MediaLayer, MediaStatus, PublicationState
from app.services import destruction, processing, storage
from app.services.storage import published_key
from tests.test_media_reads import _cast
from tests.test_race_backstops import _sql, _stage
from tests.test_worker import (
    BACKEND_DIR,
    GPS_PHOTO,
    WORKER_ENV,
    FakeStore,
    _botocore_error,
    worker,  # noqa: F401 — the fixture
    worker_settings,  # noqa: F401 — the fixture
)

SCRIPT = BACKEND_DIR / "scripts" / "restore_from_backup.py"
# A child Python's limit is for what hangs, never for what is slow: the suite's
# one named constant, 300 s (CK-108; tests/test_subprocess_limits.py).
SUBPROCESS_LIMIT = 300


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("restore_from_backup", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # Registered first, as `python scripts/...` registers `__main__`: the
    # script's dataclasses read their module while they are made.
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop(spec.name, None)


class Buckets:
    """The script's six storage calls over a FakeStore's two buckets (the
    published one and the backup), so the worker's pass and the script read
    and write the same objects."""

    def __init__(self, monkeypatch, script, store: FakeStore):
        self.store = store
        self.writes: list[str] = []
        monkeypatch.setattr(script, "_list_published", self.list_published)
        monkeypatch.setattr(script, "_list_backup", self.list_backup)
        monkeypatch.setattr(script, "_head_published", self.head_published)
        monkeypatch.setattr(script, "_head_backup", self.head_backup)
        monkeypatch.setattr(script, "_read_backup", self.read_backup)
        monkeypatch.setattr(script, "_put_published", self.put_published)

    def list_published(self, client):
        return {k: len(v[0]) for k, v in self.store.published.items() if k.startswith("media/")}

    def list_backup(self, client):
        return {k: len(v[0]) for k, v in self.store.backup.items()}

    def head_published(self, client, key):
        found = self.store.published.get(key)
        return None if found is None else len(found[0])

    def head_backup(self, client, key):
        found = self.store.backup.get(key)
        return None if found is None else len(found[0])

    def read_backup(self, client, key):
        if key not in self.store.backup:
            raise _botocore_error(404, operation="GetObject")
        return self.store.backup[key][0]

    def put_published(self, client, key, body, content_type, storage_class):
        self.writes.append(key)
        self.store.published[key] = (body, content_type, storage_class)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _real_photo(db_session_factory, cast, store: FakeStore, *, stamped: bool = True, created_at=None):
    """A `ready` photo the way the worker leaves one since CK-114: the real
    GPS fixture rendered through the real path, its three objects, its
    backup (the archival layer's bytes) and its stamp — with a caption, so a
    test can see that no word moves. The gathering's counts made true."""
    archival, web, thumbnail = processing.render_layers(GPS_PHOTO)
    born = created_at or _now()
    async with db_session_factory() as db:
        row = Media(
            gathering_id=UUID(cast.gathering_id),
            uploader_person_id=cast.uploader_person_id,
            upload_content_type="image/jpeg",
            upload_size_bytes=len(GPS_PHOTO),
            status=MediaStatus.READY,
            publication_state=PublicationState.LIVE,
            caption="words kept as they are",
            created_at=born,
            uploaded_at=born,
            published_at=born,
            backed_up_at=born if stamped else None,
        )
        db.add(row)
        await db.flush()
        for r in (archival, web, thumbnail):
            db.add(
                MediaDerivative(
                    media_id=row.id,
                    layer=r.layer,
                    storage_key=published_key(row.id, r.layer),
                    content_type=r.content_type,
                    size_bytes=r.size_bytes,
                    storage_class=r.storage_class,
                )
            )
        await db.execute(
            update(Gathering)
            .where(Gathering.id == UUID(cast.gathering_id))
            .values(
                photo_count=Gathering.photo_count + 1,
                total_bytes=Gathering.total_bytes + sum(r.size_bytes for r in (archival, web, thumbnail)),
            )
        )
        await db.commit()
        media_id = row.id
    for r in (archival, web, thumbnail):
        store.published[published_key(media_id, r.layer)] = (r.data, r.content_type, r.storage_class)
    store.backup[storage.backup_key(media_id)] = (archival.data, "image/jpeg")
    return str(media_id), {r.layer: r for r in (archival, web, thumbnail)}


async def _photo_state(db_session_factory, media_id):
    async with db_session_factory() as db:
        row = await db.get(Media, UUID(media_id))
        layers = {
            d.layer: (d.size_bytes, d.content_type, d.storage_class)
            for d in (
                await db.execute(select(MediaDerivative).where(MediaDerivative.media_id == UUID(media_id)))
            ).scalars()
        }
        gathering = await db.get(Gathering, row.gathering_id)
        return row, layers, gathering


async def _invariants_hold(db_session_factory, gathering_id) -> None:
    """The verifier's two count invariants, for one gathering."""
    async with db_session_factory() as db:
        gathering = await db.get(Gathering, UUID(str(gathering_id)))
        layers = await db.scalar(
            select(func.coalesce(func.sum(MediaDerivative.size_bytes), 0))
            .join(Media, Media.id == MediaDerivative.media_id)
            .where(Media.gathering_id == gathering.id, Media.status == MediaStatus.READY)
        )
        ready = await db.scalar(
            select(func.count()).select_from(Media).where(
                Media.gathering_id == gathering.id, Media.status == MediaStatus.READY
            )
        )
    assert gathering.total_bytes == layers
    assert gathering.photo_count == ready


def _answers(*replies):
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return replies[len(asked) - 1]

    ask.asked = asked
    return ask


# --- --check ---------------------------------------------------------------------------


async def test_check_on_an_empty_deploy_finds_nothing_and_exits_0(script, db_session_factory, worker, monkeypatch, capsys):
    Buckets(monkeypatch, script, FakeStore(monkeypatch))
    code = await script.run([], ask=_answers(), session_factory=db_session_factory, client=worker)
    out = capsys.readouterr().out
    assert code == 0
    assert "nothing changed" in out.lower()
    for line in (
        "ready photos: 0",
        "missing a published layer: 0",
        "missing their backup: 0",
        "waiting for a backup (backed_up_at is NULL): 0",
        "orphans: 0",
    ):
        assert line in out, line


async def test_check_changes_nothing_and_names_ids_never_a_key_or_a_url(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    buckets = Buckets(monkeypatch, script, store)
    t0 = _now() - timedelta(hours=1)
    whole, _ = await _real_photo(db_session_factory, cast, store, created_at=t0)
    no_web, _ = await _real_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=1))
    del store.published[published_key(UUID(no_web), MediaLayer.WEB)]
    lost_backup, _ = await _real_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=2))
    del store.backup[storage.backup_key(UUID(lost_backup))]
    waiting, _ = await _real_photo(db_session_factory, cast, store, stamped=False, created_at=t0 + timedelta(minutes=3))
    del store.backup[storage.backup_key(UUID(waiting))]
    # A backup whose photo was destroyed (the defect class: must be 0 on a
    # real deploy) and one whose photo is still being processed (in flight).
    destroyed, _ = await _real_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=4))
    in_flight, _ = await _real_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=5))
    async with db_session_factory() as db:
        await db.execute(update(Media).where(Media.id == UUID(destroyed)).values(status=MediaStatus.DESTROYED))
        await db.execute(update(Media).where(Media.id == UUID(in_flight)).values(status=MediaStatus.PROCESSING))
        await db.commit()
    for media_id in (destroyed, in_flight):
        for layer in MediaLayer:
            store.published.pop(published_key(UUID(media_id), layer), None)
    before_db = {m: await _photo_state(db_session_factory, m) for m in (whole, no_web, lost_backup, waiting)}
    before_store = (dict(store.published), dict(store.backup))

    capsys.readouterr()
    code = await script.run(["--check"], ask=_answers(), session_factory=db_session_factory, client=worker)
    out = capsys.readouterr().out
    assert code == 3  # something to put back, and an orphan

    found = await script.check(db_session_factory, worker)
    assert found.ready == 4
    assert found.missing_layers == {UUID(no_web): [MediaLayer.WEB]}
    assert sorted(found.missing_backup) == sorted([UUID(lost_backup), UUID(waiting)])
    assert found.unstamped == [UUID(waiting)]
    assert found.orphans == [destroyed]
    assert found.in_flight == [UUID(in_flight)]
    assert found.unrecoverable == []

    for media_id in (no_web, lost_backup, waiting, destroyed):
        assert media_id in out, media_id
    assert "missing a published layer: 1" in out and "orphans: 1" in out
    # Never a key, a URL or a word.
    assert "media/" not in out and "http" not in out and "words kept" not in out
    # And nothing changed, anywhere.
    assert buckets.writes == []
    assert (dict(store.published), dict(store.backup)) == before_store
    for media_id, state in before_db.items():
        row, layers, gathering = await _photo_state(db_session_factory, media_id)
        assert (row.backed_up_at, layers, gathering.total_bytes) == (state[0].backed_up_at, state[1], state[2].total_bytes)


# --- --apply ---------------------------------------------------------------------------


async def test_apply_puts_the_archival_layer_back_as_the_backups_bytes_unchanged(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    buckets = Buckets(monkeypatch, script, store)
    media_id, renditions = await _real_photo(db_session_factory, cast, store)
    key = published_key(UUID(media_id), MediaLayer.ARCHIVAL)
    del store.published[key]
    before = await _photo_state(db_session_factory, media_id)

    ask = _answers("y")
    code = await script.run(
        ["--apply", "--media", media_id], ask=ask, session_factory=db_session_factory, client=worker
    )
    assert code == 0 and len(ask.asked) == 1
    # Byte for byte the backup — never decoded and encoded again.
    assert store.published[key] == (store.backup[storage.backup_key(UUID(media_id))][0], "image/jpeg", "STANDARD_IA")
    assert store.published[key][0] == renditions[MediaLayer.ARCHIVAL].data
    assert buckets.writes == [key]
    after = await _photo_state(db_session_factory, media_id)
    assert after[1] == before[1] and after[2].total_bytes == before[2].total_bytes
    await _invariants_hold(db_session_factory, cast.gathering_id)


async def test_apply_renders_the_two_shown_layers_again_and_keeps_the_record_true(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    Buckets(monkeypatch, script, store)
    media_id, renditions = await _real_photo(db_session_factory, cast, store)
    # The record of the lost layers says other sizes than a fresh render will
    # make (as it may: a layer rendered again from the print-size copy can
    # differ from the one lost) — the counts kept true to the record first.
    async with db_session_factory() as db:
        for layer, extra in ((MediaLayer.WEB, 1000), (MediaLayer.THUMBNAIL, 77)):
            await db.execute(
                update(MediaDerivative)
                .where(MediaDerivative.media_id == UUID(media_id), MediaDerivative.layer == layer)
                .values(size_bytes=MediaDerivative.size_bytes + extra)
            )
        await db.execute(
            update(Gathering).where(Gathering.id == UUID(cast.gathering_id)).values(total_bytes=Gathering.total_bytes + 1077)
        )
        await db.commit()
    await _invariants_hold(db_session_factory, cast.gathering_id)
    for layer in (MediaLayer.WEB, MediaLayer.THUMBNAIL):
        del store.published[published_key(UUID(media_id), layer)]
    before_row, before_layers, before_gathering = await _photo_state(db_session_factory, media_id)

    code = await script.run(
        ["--apply", "--media", media_id], ask=_answers("y"), session_factory=db_session_factory, client=worker
    )
    assert code == 0
    web, thumbnail = processing.render_cover_layers(renditions[MediaLayer.ARCHIVAL].data)
    for rendition in (web, thumbnail):
        assert store.published[published_key(UUID(media_id), rendition.layer)] == (
            rendition.data,
            rendition.content_type,
            rendition.storage_class,
        )
    row, layers, gathering = await _photo_state(db_session_factory, media_id)
    assert layers[MediaLayer.WEB][0] == len(web.data)
    assert layers[MediaLayer.THUMBNAIL][0] == len(thumbnail.data)
    assert layers[MediaLayer.ARCHIVAL] == before_layers[MediaLayer.ARCHIVAL]
    moved = (len(web.data) - before_layers[MediaLayer.WEB][0]) + (len(thumbnail.data) - before_layers[MediaLayer.THUMBNAIL][0])
    assert gathering.total_bytes == before_gathering.total_bytes + moved
    await _invariants_hold(db_session_factory, cast.gathering_id)
    # Nothing else of the photo moved: not the count, the rung, the publication or a word.
    assert gathering.photo_count == before_gathering.photo_count
    assert (row.status, row.publication_state, row.caption, row.backed_up_at) == (
        before_row.status,
        before_row.publication_state,
        before_row.caption,
        before_row.backed_up_at,
    )


async def test_apply_asks_once_and_writes_nothing_without_a_y(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    buckets = Buckets(monkeypatch, script, store)
    media_id, _ = await _real_photo(db_session_factory, cast, store)
    del store.published[published_key(UUID(media_id), MediaLayer.WEB)]
    for reply in ("", "n", "yes please", "Y "):
        ask = _answers(reply)
        code = await script.run(["--apply", "--all-missing"], ask=ask, session_factory=db_session_factory, client=worker)
        if reply.strip().lower() == "y":
            assert code == 0
        else:
            assert code == 2 and buckets.writes == [], reply
        assert len(ask.asked) == 1, reply
    assert buckets.writes == [published_key(UUID(media_id), MediaLayer.WEB)]


async def test_apply_touches_no_photo_that_is_not_ready(script, client, capsys, db_session_factory, worker, monkeypatch):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    buckets = Buckets(monkeypatch, script, store)
    media_id, _ = await _real_photo(db_session_factory, cast, store)
    for layer in MediaLayer:
        del store.published[published_key(UUID(media_id), layer)]
    async with db_session_factory() as db:
        row = await db.get(Media, UUID(media_id))
        assert await destruction.mark_for_destruction(db, row)
        await db.commit()
    capsys.readouterr()
    code = await script.run(
        ["--apply", "--media", media_id], ask=_answers("y"), session_factory=db_session_factory, client=worker
    )
    out = capsys.readouterr().out
    assert code == 3
    assert "not a ready photo" in out and media_id in out
    assert buckets.writes == []
    assert all(published_key(UUID(media_id), layer) not in store.published for layer in MediaLayer)


async def test_all_missing_puts_back_every_photo_and_a_lost_backup_heals_through_the_pass(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    Buckets(monkeypatch, script, store)
    no_thumb, _ = await _real_photo(db_session_factory, cast, store)
    del store.published[published_key(UUID(no_thumb), MediaLayer.THUMBNAIL)]
    lost, renditions = await _real_photo(db_session_factory, cast, store)
    del store.backup[storage.backup_key(UUID(lost))]

    code = await script.run(["--apply", "--all-missing"], ask=_answers("y"), session_factory=db_session_factory, client=worker)
    assert code == 0
    assert published_key(UUID(no_thumb), MediaLayer.THUMBNAIL) in store.published
    # The lost backup's photo is reopened for the pass, which copies it.
    row, _, _ = await _photo_state(db_session_factory, lost)
    assert row.backed_up_at is None
    result = await worker_module._backup_pass(db_session_factory, worker)
    assert result.copied == 1
    assert store.backup[storage.backup_key(UUID(lost))] == (renditions[MediaLayer.ARCHIVAL].data, "image/jpeg")
    found = await script.check(db_session_factory, worker)
    assert (found.missing_layers, found.missing_backup, found.unstamped, found.orphans) == ({}, [], [], [])
    await _invariants_hold(db_session_factory, cast.gathering_id)


async def test_a_photo_missing_a_layer_and_its_backup_is_named_and_left(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    buckets = Buckets(monkeypatch, script, store)
    media_id, _ = await _real_photo(db_session_factory, cast, store)
    del store.published[published_key(UUID(media_id), MediaLayer.WEB)]
    del store.backup[storage.backup_key(UUID(media_id))]
    found = await script.check(db_session_factory, worker)
    assert found.unrecoverable == [UUID(media_id)]
    capsys.readouterr()
    code = await script.run(["--apply", "--media", media_id], ask=_answers("y"), session_factory=db_session_factory, client=worker)
    out = capsys.readouterr().out
    assert code == 3 and "no backup" in out and media_id in out
    assert buckets.writes == []


async def test_a_photo_marked_before_the_restore_takes_it_is_left_alone(
    script, client, capsys, db_session_factory, worker, monkeypatch
):
    # The restore holds the photo's row while it writes (the backup pass's
    # lock, the same order): a mark that lands first is seen under the lock,
    # and nothing is put back for a photo on its way to destruction.
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    buckets = Buckets(monkeypatch, script, store)
    media_id, _ = await _real_photo(db_session_factory, cast, store)
    del store.published[published_key(UUID(media_id), MediaLayer.WEB)]

    def the_restores_lock(statement) -> bool:
        if not isinstance(statement, Select):
            return False
        sql = _sql(statement)
        return "FROM media" in sql and "FOR UPDATE" in sql

    async def competitor():
        async with db_session_factory() as db:
            row = await db.get(Media, UUID(media_id))
            assert await destruction.mark_for_destruction(db, row)
            await db.commit()

    staged = _stage(monkeypatch, when=the_restores_lock, competitor=competitor, before=True)
    code = await script.run(["--apply", "--media", media_id], ask=_answers("y"), session_factory=db_session_factory, client=worker)
    assert staged["fired"]
    assert code == 3 and buckets.writes == []


def test_the_arguments_that_make_no_sense_are_refused(script, capsys):
    for argv in (
        ["--apply"],
        ["--media", "11111111-2222-3333-4444-555555555555"],
        ["--all-missing"],
        ["--apply", "--all-missing", "--media", "11111111-2222-3333-4444-555555555555"],
        ["--apply", "--media", "not-an-id"],
        ["--check", "--apply", "--all-missing"],
    ):
        code = asyncio.run(script.run(argv, ask=_answers(), session_factory=None, client=None))
        assert code == 2, argv


def test_the_script_reads_the_workers_settings_and_never_the_apis():
    # It runs in a worker's Shell, where the worker's seven are set and the
    # API's are not: loading it constructs no web Settings and no web engine.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(WORKER_ENV)
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('r', {str(SCRIPT)!r})\n"
            "m = importlib.util.module_from_spec(spec); sys.modules['r'] = m; spec.loader.exec_module(m)\n"
            "import app.config\n"
            "print('settings' in vars(app.config), 'app.db' in sys.modules)\n",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_LIMIT,
    )
    assert probe.returncode == 0, probe.stderr
    assert probe.stdout.split() == ["False", "False"], probe.stdout

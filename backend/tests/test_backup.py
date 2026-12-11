"""CK-114 — a backup of every photo, for CoveyKeep's own failures (the
kickoff's THE DESIGN A to E; Steven's decision of 2026-12-10, WON 1.427.0).

Every photo's print-size copy (the archival layer) is copied into a third,
private bucket, which the WORKER alone reaches, and the copy lives exactly as
long as the photo:

- A. `WorkerSettings` names the bucket (`R2_BUCKET_BACKUP`, required); the
  API's `Settings` has no field for it;
- B. the key is `storage.backup_key(id)` — the published archival key, in the
  other bucket — and every backup write is Infrequent Access, through the
  WorkerClient alone;
- C. the copy is written BEFORE `ready`, and `backed_up_at` is stamped in the
  one guarded statement that moves the row to `ready`: no path marks a photo
  ready without its backup;
- D. the backup pass copies every `ready` photo whose stamp is NULL (the photos
  ready before this phase, and a lost backup the restore script re-opened),
  from an idle poll, a batch at a time, under the row's lock;
- E. the destruction deletes the backup after the three published objects and
  before `destroyed` is committed, and the settle clears the stamp: no path
  keeps a backup of a destroyed photo. The race between D and a mark is
  staged in both orders.

No network: the worker's storage calls are stubbed at `app.services.ingest`'s
names (test_worker.py's FakeStore, which carries the backup bucket since this
phase) or, for storage.py's own functions, at a recording stand-in for the
botocore client. Every new name is reached through its module at call time,
so each test fails on its own against the code before this phase.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from botocore.exceptions import ClientError
from sqlalchemy import Select, event, func, select, update

from app import worker as worker_module
from app.config import Settings, WorkerSettings
from app.db import engine
from app.models import Gathering, Media, MediaDerivative, MediaLayer, MediaStatus, PublicationState
from app.services import destruction, ingest, processing, storage
from app.services.ingest import ERROR_CREDENTIAL_REJECTED, RETRY_BACKOFF
from app.services.storage import published_key, quarantine_key, worker_client
from app.worker import Poll, poll_once, run
from tests.test_media_reads import LAYER_SPECS, _cast, _photograph
from tests.test_race_backstops import _sql, _stage, _until_the_route_waits_on_the_gathering
from tests.test_worker import (
    GPS_PHOTO,
    WORKER_ENV,
    FakeStore,
    _botocore_error,
    _ready_state,
    _row,
    _uploaded_row,
    _xml_error,
    worker,  # noqa: F401 — the fixture
    worker_settings,  # noqa: F401 — the fixture
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _backup_key(media_id) -> str:
    return storage.backup_key(UUID(str(media_id)))


async def _ready_photo(db_session_factory, cast, store: FakeStore, **kwargs) -> str:
    """A `ready` photo planted the way the worker leaves one BEFORE this phase:
    three derivative rows, its three objects in the published bucket, and NO
    backup — `backed_up_at` NULL. The counts are made true, so a destruction
    starts from honest numbers."""
    media_id = await _photograph(db_session_factory, cast, **kwargs)
    for layer, (content_type, _size, storage_class) in LAYER_SPECS.items():
        body = f"{layer.value}-bytes-of-{media_id}".encode()
        store.published[published_key(UUID(media_id), layer)] = (body, content_type, storage_class)
    async with db_session_factory() as db:
        await db.execute(
            update(Gathering)
            .where(Gathering.id == UUID(cast.gathering_id))
            .values(
                photo_count=Gathering.photo_count + 1,
                total_bytes=Gathering.total_bytes + sum(size for _, size, _ in LAYER_SPECS.values()),
            )
        )
        await db.commit()
    return media_id


async def _stamp(db_session_factory, media_id) -> datetime | None:
    async with db_session_factory() as db:
        return await db.scalar(select(Media.backed_up_at).where(Media.id == UUID(str(media_id))))


async def _status(db_session_factory, media_id) -> MediaStatus:
    async with db_session_factory() as db:
        return await db.scalar(select(Media.status).where(Media.id == UUID(str(media_id))))


async def _mark(db_session_factory, media_id) -> bool:
    async with db_session_factory() as db:
        row = await db.get(Media, UUID(str(media_id)))
        marked = await destruction.mark_for_destruction(db, row)
        await db.commit()
        return marked


# --- A. the bucket's name, the worker's alone ------------------------------------------


def test_the_worker_settings_name_the_backup_bucket_and_the_apis_do_not(monkeypatch):
    field = WorkerSettings.model_fields.get("r2_bucket_backup")
    assert field is not None and field.is_required()
    # A bucket's name grants nothing — the token's scope is what reaches it —
    # but the API never sees even the name (THE DESIGN A, pinned).
    assert not [name for name in Settings.model_fields if "backup" in name]
    for name, value in WORKER_ENV.items():
        monkeypatch.setenv(name, value)
    assert WorkerSettings(_env_file=None).r2_bucket_backup == "test-backup"


def test_the_worker_client_knows_the_backup_bucket_and_shows_no_key(worker):
    assert worker.backup_bucket == "test-backup"
    shown = repr(worker)
    assert "test-backup" in shown
    assert WORKER_ENV["R2_WORKER_ACCESS_KEY_ID"] not in shown and "r2.invalid" not in shown


# --- B. the key and the store calls --------------------------------------------------


def test_the_backup_key_is_the_published_archival_key():
    media_id = UUID("11111111-2222-3333-4444-555555555555")
    assert storage.backup_key(media_id) == "media/11111111-2222-3333-4444-555555555555/archival"
    assert storage.backup_key(media_id) == published_key(media_id, MediaLayer.ARCHIVAL)


class _Raw:
    """A stand-in for the botocore client: records each call, answers what it
    is told, and pages a listing."""

    def __init__(self, *, raises: Exception | None = None, pages: list[dict] | None = None, head=None, body=b""):
        self.calls: list[tuple[str, dict]] = []
        self.raises = raises
        self.pages = list(pages or [])
        self.head = head
        self.body = body

    def _call(self, name, kwargs):
        self.calls.append((name, kwargs))
        if self.raises:
            raise self.raises

    def put_object(self, **kwargs):
        self._call("put_object", kwargs)

    def delete_object(self, **kwargs):
        self._call("delete_object", kwargs)

    def head_object(self, **kwargs):
        self._call("head_object", kwargs)
        return {"ContentLength": self.head, "ContentType": "image/jpeg"}

    def get_object(self, **kwargs):
        self._call("get_object", kwargs)

        class _Body:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

        return {"Body": _Body(self.body)}

    def list_objects_v2(self, **kwargs):
        self._call("list_objects_v2", kwargs)
        return self.pages.pop(0)


def _worker_with(raw) -> storage.WorkerClient:
    return storage.WorkerClient(
        raw=raw, quarantine_bucket="test-quarantine", published_bucket="test-published", backup_bucket="test-backup"
    )


def test_every_backup_write_is_infrequent_access_into_the_backup_bucket():
    raw = _Raw()
    storage.put_backup_object(_worker_with(raw), key="media/x/archival", body=b"jpeg", content_type="image/jpeg")
    assert raw.calls == [
        (
            "put_object",
            {
                "Bucket": "test-backup",
                "Key": "media/x/archival",
                "Body": b"jpeg",
                "ContentType": "image/jpeg",
                "ContentLength": 4,
                "StorageClass": "STANDARD_IA",
            },
        )
    ]
    # One spelling, the archival layer's own (processing.py), named once.
    assert storage.BACKUP_STORAGE_CLASS == processing.STORAGE_CLASS_INFREQUENT_ACCESS


def test_the_backup_and_published_reads_take_the_worker_client_alone():
    upload = storage.UploadClient(raw=_Raw(), bucket="test-quarantine")
    serve = storage.ServeClient(raw=_Raw(), bucket="test-published")
    calls = (
        lambda c: storage.put_backup_object(c, key="k", body=b"x", content_type="image/jpeg"),
        lambda c: storage.head_backup_object(c, key="k"),
        lambda c: storage.read_backup_object(c, key="k"),
        lambda c: storage.delete_backup_object(c, key="k"),
        lambda c: storage.list_backup_objects(c),
        lambda c: storage.read_published_object(c, key="k"),
        lambda c: storage.head_published_object(c, key="k"),
        lambda c: storage.list_published_objects(c),
    )
    for call in calls:
        for client in (upload, serve):
            with pytest.raises(TypeError, match="WorkerClient"):
                call(client)
    assert upload.raw.calls == [] and serve.raw.calls == []


def test_deleting_an_absent_backup_is_a_success_and_nothing_else_is():
    for code, status in (("NoSuchKey", 404), ("404", 404), ("NotFound", 404)):
        raw = _Raw(raises=ClientError({"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "DeleteObject"))
        assert storage.delete_backup_object(_worker_with(raw), key="media/x/archival") is None
        assert raw.calls == [("delete_object", {"Bucket": "test-backup", "Key": "media/x/archival"})]
    for code, status in (("AccessDenied", 403), ("InternalError", 500)):
        raw = _Raw(raises=ClientError({"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "DeleteObject"))
        with pytest.raises(ClientError):
            storage.delete_backup_object(_worker_with(raw), key="media/x/archival")


def test_a_head_answers_the_size_or_none_in_either_bucket():
    present = _Raw(head=123)
    assert storage.head_backup_object(_worker_with(present), key="media/x/archival") == 123
    assert storage.head_published_object(_worker_with(present), key="media/x/web") == 123
    assert [call[1]["Bucket"] for call in present.calls] == ["test-backup", "test-published"]
    absent = _Raw(raises=_botocore_error(404))  # a HEAD's bodiless 404, as botocore raises it
    assert storage.head_backup_object(_worker_with(absent), key="media/x/archival") is None
    assert storage.head_published_object(_worker_with(absent), key="media/x/web") is None
    with pytest.raises(ClientError):
        storage.head_backup_object(_worker_with(_Raw(raises=_botocore_error(403))), key="k")


def test_a_read_comes_from_the_bucket_it_names():
    raw = _Raw(body=b"the-bytes")
    assert storage.read_backup_object(_worker_with(raw), key="media/x/archival") == b"the-bytes"
    assert storage.read_published_object(_worker_with(raw), key="media/x/archival") == b"the-bytes"
    assert [(name, kw["Bucket"]) for name, kw in raw.calls] == [("get_object", "test-backup"), ("get_object", "test-published")]


def test_a_listing_pages_through_every_photo_key_and_answers_sizes():
    raw = _Raw(
        pages=[
            {"Contents": [{"Key": "media/a/archival", "Size": 10}], "IsTruncated": True, "NextContinuationToken": "t1"},
            {"Contents": [{"Key": "media/b/archival", "Size": 20}], "IsTruncated": False},
        ]
    )
    assert storage.list_backup_objects(_worker_with(raw)) == {"media/a/archival": 10, "media/b/archival": 20}
    assert raw.calls[0] == ("list_objects_v2", {"Bucket": "test-backup", "Prefix": "media/"})
    assert raw.calls[1] == ("list_objects_v2", {"Bucket": "test-backup", "Prefix": "media/", "ContinuationToken": "t1"})
    # The published listing is the photographs' keyspace alone: never covers/.
    raw = _Raw(pages=[{"IsTruncated": False}])
    assert storage.list_published_objects(_worker_with(raw)) == {}
    assert raw.calls == [("list_objects_v2", {"Bucket": "test-published", "Prefix": "media/"})]


# --- C. written before `ready` ---------------------------------------------------------


async def test_a_photo_goes_ready_only_after_its_backup_is_written(db_session_factory, worker, monkeypatch):
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    seen = []

    async def watch(key):
        seen.append((key, await _status(db_session_factory, row.id), await _stamp(db_session_factory, row.id)))

    store.on_put_backup = watch
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED

    # At the backup's write the row was still `processing`, unstamped: the
    # copy exists before `ready` is committed, never after.
    assert seen == [(_backup_key(row.id), MediaStatus.PROCESSING, None)]
    archival = store.published[published_key(row.id, MediaLayer.ARCHIVAL)]
    # The backup IS the archival layer's bytes, in the other bucket.
    assert store.backup == {_backup_key(row.id): (archival[0], "image/jpeg")}
    r, derivatives, _ = await _ready_state(db_session_factory, row.id)
    assert r.status is MediaStatus.READY and r.backed_up_at is not None
    archival_row = next(d for d in derivatives if d.layer is MediaLayer.ARCHIVAL)
    assert archival_row.size_bytes == len(store.backup[_backup_key(row.id)][0])
    # The order: three published writes, the backup, then (after the commit)
    # the original.
    assert store.stages() == ["head", "read", "put", "put", "put", "put_backup", "delete"]


async def test_the_stamp_rides_the_one_statement_that_moves_the_row_to_ready(
    db_session_factory, worker, monkeypatch
):
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE MEDIA"):
            statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)
    stamped = [s for s in statements if "backed_up_at" in s]
    # Exactly one statement writes the stamp, and it is the guarded `ready`
    # settle: the status, under this claim's stamp. Never a second statement.
    assert len(stamped) == 1, statements
    set_part, where_part = stamped[0].split("WHERE", 1)
    assert "status=" in set_part.replace(" ", "") and "backed_up_at=" in set_part.replace(" ", "")
    assert "claimed_at" in where_part
    assert (await _row(db_session_factory, row.id)).status is MediaStatus.READY


async def test_a_backup_write_that_fails_is_transient_and_the_row_never_goes_ready_without_it(
    db_session_factory, worker, monkeypatch
):
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    store.raise_on["put_backup"] = _botocore_error(500, operation="PutObject", body=_xml_error("InternalError"))
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.attempts, r.backed_up_at) == (MediaStatus.UPLOADED, 1, None)
    assert r.available_at == t0 + RETRY_BACKOFF[0]
    assert "write" in r.last_error and "InternalError" in r.last_error
    assert derivatives == [] and (gathering.total_bytes, gathering.photo_count) == (0, 0)
    assert store.backup == {}

    # The retry rewrites everything, the backup included, and only then is it ready.
    del store.raise_on["put_backup"]
    assert await poll_once(db_session_factory, worker, t0 + RETRY_BACKOFF[0]) is Poll.PROCESSED
    r = await _row(db_session_factory, row.id)
    assert r.status is MediaStatus.READY and r.backed_up_at is not None
    assert set(store.backup) == {_backup_key(row.id)}


async def test_a_rejected_credential_on_the_backup_write_releases_the_row_unpenalized(
    db_session_factory, worker, monkeypatch
):
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    # The shape a PUT's refusal arrives in: a named code in an XML body.
    store.raise_on["put_backup"] = _botocore_error(403, operation="PutObject", body=_xml_error("AccessDenied"))
    assert await poll_once(db_session_factory, worker, t0) is Poll.BACKOFF
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.available_at) == (MediaStatus.UPLOADED, 0, t0)
    assert (r.last_error, r.backed_up_at) == (ERROR_CREDENTIAL_REJECTED, None)
    # And the HEAD's bodiless shape on the same write releases it too (CK-61).
    store.raise_on["put_backup"] = _botocore_error(401, operation="PutObject")
    assert await poll_once(db_session_factory, worker, t0) is Poll.BACKOFF
    assert (await _row(db_session_factory, row.id)).status is MediaStatus.UPLOADED


# --- D. the backup pass ----------------------------------------------------------------


def test_the_passs_numbers():
    assert worker_module.BACKUP_BATCH == 10
    assert worker_module.BACKUP_INTERVAL == 15 * 60.0
    # Read against the sweep's: the same interval once nothing waits, and a
    # batch half the sweep's, because a copy is a read and a write of the
    # print-size copy where a mark is two statements.
    assert worker_module.BACKUP_INTERVAL == worker_module.SWEEP_INTERVAL
    assert worker_module.BACKUP_BATCH < worker_module.SWEEP_BATCH


async def test_the_pass_backs_up_a_photo_ready_before_this_phase_and_stamps_it(
    client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    assert await _stamp(db_session_factory, media_id) is None

    result = await worker_module._backup_pass(db_session_factory, worker)
    assert (result.copied, result.waiting) == (1, 0)
    archival = store.published[published_key(UUID(media_id), MediaLayer.ARCHIVAL)]
    # The published archival object's bytes, unchanged, with the derivative
    # row's content type.
    assert store.backup == {_backup_key(media_id): (archival[0], "image/jpeg")}
    assert await _stamp(db_session_factory, media_id) is not None
    # It reads and writes; it deletes nothing, anywhere.
    assert store.stages() == ["read_published", "put_backup"]

    # A second pass finds nothing to do.
    again = await worker_module._backup_pass(db_session_factory, worker)
    assert (again.copied, again.waiting) == (0, 0)
    assert store.stages() == ["read_published", "put_backup"]


async def test_the_pass_takes_the_oldest_first_a_batch_at_a_time_and_says_counts_alone(
    client, capsys, db_session_factory, worker, monkeypatch, caplog
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    t0 = _now() - timedelta(days=1)
    ids = [
        await _ready_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=n)) for n in range(3)
    ]
    monkeypatch.setattr(worker_module, "BACKUP_BATCH", 2)
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        first = await worker_module._backup_pass(db_session_factory, worker)
    assert (first.copied, first.waiting) == (2, 1)
    assert [await _stamp(db_session_factory, i) is not None for i in ids] == [True, True, False]
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("backup pass:")]
    assert lines == ["backup pass: 2 photo(s) backed up; 1 still waiting"]
    for media_id in ids:
        assert media_id not in caplog.text and _backup_key(media_id) not in caplog.text

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        second = await worker_module._backup_pass(db_session_factory, worker, after=first.after)
    assert (second.copied, second.waiting) == (1, 0)
    assert [r.getMessage() for r in caplog.records if r.getMessage().startswith("backup pass:")] == [
        "backup pass: 1 photo(s) backed up; 0 still waiting"
    ]
    # A pass that copied nothing says nothing.
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        third = await worker_module._backup_pass(db_session_factory, worker)
    assert third.copied == 0 and not [r for r in caplog.records if r.getMessage().startswith("backup pass:")]


async def test_a_photo_whose_print_size_copy_is_missing_never_holds_up_the_others(
    client, capsys, db_session_factory, worker, monkeypatch, caplog
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    t0 = _now() - timedelta(days=1)
    ids = [
        await _ready_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=n)) for n in range(3)
    ]
    # The two OLDEST have lost their print-size copy: the pass cannot back
    # them up (the restore script's --check names them) and must not spend
    # every pass on them.
    for media_id in ids[:2]:
        del store.published[published_key(UUID(media_id), MediaLayer.ARCHIVAL)]
    monkeypatch.setattr(worker_module, "BACKUP_BATCH", 2)
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        first = await worker_module._backup_pass(db_session_factory, worker)
        second = await worker_module._backup_pass(db_session_factory, worker, after=first.after)
    assert (first.copied, first.missing, first.more) == (0, 2, True)
    assert (second.copied, second.missing) == (1, 0)
    assert await _stamp(db_session_factory, ids[2]) is not None
    assert "print-size copy" in caplog.text and "restore_from_backup.py --check" in caplog.text
    for media_id in ids:
        assert _backup_key(media_id) not in caplog.text


async def test_a_binned_photo_is_backed_up_too_and_keeps_its_copy_until_destroyed(
    client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(
        db_session_factory, cast, store, publication_state=PublicationState.REMOVED, removed_at=_now()
    )
    result = await worker_module._backup_pass(db_session_factory, worker)
    assert result.copied == 1 and set(store.backup) == {_backup_key(media_id)}


async def test_the_loop_runs_the_pass_from_idle_and_once_drains_it(db_session_factory, worker, monkeypatch, client, capsys):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    t0 = _now() - timedelta(days=1)
    ids = [
        await _ready_photo(db_session_factory, cast, store, created_at=t0 + timedelta(minutes=n)) for n in range(3)
    ]
    monkeypatch.setattr(worker_module, "BACKUP_BATCH", 2)
    # And an upload waiting in the queue: the queue drains FIRST, as for the sweep.
    upload = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=_now())
    store.quarantine[quarantine_key(upload.id)] = GPS_PHOTO
    slept = []

    async def sleep(seconds):
        slept.append(seconds)

    assert await run(db_session_factory, worker, stop=asyncio.Event(), once=True, sleep=sleep) == 0
    assert slept == []
    assert [await _stamp(db_session_factory, i) is not None for i in ids] == [True, True, True]
    assert (await _row(db_session_factory, upload.id)).status is MediaStatus.READY
    stages = store.stages()
    assert stages.index("delete") < stages.index("read_published")  # the upload, settled before the pass
    assert len(store.backup) == 4


async def test_after_the_backlog_the_pass_waits_its_interval(db_session_factory, worker, monkeypatch):
    FakeStore(monkeypatch)
    passes = []
    real = worker_module._backup_pass

    async def counted(*args, **kwargs):
        passes.append(1)
        return await real(*args, **kwargs)

    monkeypatch.setattr(worker_module, "_backup_pass", counted)
    stop = asyncio.Event()
    now = [1000.0]
    sleeps = []

    async def sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds
        if len(sleeps) >= 4:
            stop.set()

    await run(db_session_factory, worker, stop=stop, sleep=sleep, clock=lambda: now[0])
    # Nothing waits: one pass at the first idle poll, then none until the
    # interval has passed — four idle sleeps of about five seconds each.
    assert passes == [1]


# --- the race with a mark, staged both ways (THE DESIGN E) -----------------------------


def _the_passs_lock(statement) -> bool:
    if not isinstance(statement, Select):
        return False
    sql = _sql(statement)
    return "FROM media" in sql and "FOR UPDATE" in sql and "backed_up_at IS NULL" in sql


async def test_a_photo_marked_before_the_pass_takes_it_is_passed_over_and_no_copy_is_left(
    client, capsys, db_session_factory, worker, monkeypatch
):
    # ORDER ONE: the person deletes the photo and the destruction finishes
    # after the pass read the print-size copy and before it took the row. The
    # pass's guard, read under the row's lock, sees the photo is no longer
    # `ready` and writes nothing — so no copy outlives the photo.
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)

    async def competitor():
        assert await _mark(db_session_factory, media_id)
        assert await poll_once(db_session_factory, worker) is Poll.PROCESSED  # the destruction, done

    staged = _stage(monkeypatch, when=_the_passs_lock, competitor=competitor, before=True)
    result = await worker_module._backup_pass(db_session_factory, worker)
    assert staged["fired"]
    assert result.copied == 0
    assert await _status(db_session_factory, media_id) is MediaStatus.DESTROYED
    assert store.backup == {} and "put_backup" not in store.stages()
    assert await _stamp(db_session_factory, media_id) is None


async def test_a_mark_that_arrives_while_the_pass_holds_the_photo_waits_and_the_destruction_takes_the_copy(
    client, capsys, db_session_factory, worker, monkeypatch
):
    # ORDER TWO: the pass has the row's lock when the person deletes the
    # photo. The mark waits on that lock, the pass writes and stamps the copy
    # and commits, then the mark takes the row — and the destruction deletes
    # the copy with the photo's other three.
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    held = {}

    async def competitor():
        task = asyncio.create_task(_mark(db_session_factory, media_id))
        held["task"] = task
        held["seen"], _ = await _until_the_route_waits_on_the_gathering(db_session_factory, task)

    staged = _stage(monkeypatch, when=_the_passs_lock, competitor=competitor)
    result = await worker_module._backup_pass(db_session_factory, worker)
    assert staged["fired"]
    assert held["seen"] == "waiting"  # the mark waited on the pass's lock
    assert result.copied == 1
    assert await held["task"] is True  # and then marked the photo
    assert set(store.backup) == {_backup_key(media_id)}

    assert await poll_once(db_session_factory, worker) is Poll.PROCESSED
    assert await _status(db_session_factory, media_id) is MediaStatus.DESTROYED
    assert store.backup == {}
    assert await _stamp(db_session_factory, media_id) is None


# --- E. deleted with its photo ---------------------------------------------------------


async def test_the_destruction_deletes_the_backup_after_the_three_and_before_destroyed(
    client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    assert (await worker_module._backup_pass(db_session_factory, worker)).copied == 1
    assert await _mark(db_session_factory, media_id)
    observed = []

    async def watch(key):
        async with db_session_factory() as other:
            status = await other.scalar(select(Media.status).where(Media.id == UUID(media_id)))
            layers = await other.scalar(
                select(func.count(MediaDerivative.id)).where(MediaDerivative.media_id == UUID(media_id))
            )
        observed.append((key, status, layers, dict(store.published)))

    store.on_delete_backup = watch
    assert await poll_once(db_session_factory, worker) is Poll.PROCESSED
    # At the backup's delete: the three published objects already gone, the
    # row still `destroying` with its derivative rows — delete-first, CK-54's order.
    assert observed == [(_backup_key(media_id), MediaStatus.DESTROYING, 3, {})]
    assert store.stages()[-4:] == ["delete_published"] * 3 + ["delete_backup"]
    assert store.backup == {}
    row = await _row(db_session_factory, media_id)
    assert (row.status, row.backed_up_at) == (MediaStatus.DESTROYED, None)


async def test_a_backup_that_cannot_be_deleted_keeps_the_row_destroying(
    client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    assert (await worker_module._backup_pass(db_session_factory, worker)).copied == 1
    assert await _mark(db_session_factory, media_id)
    store.raise_on["delete_backup"] = _botocore_error(500, operation="DeleteObject", body=_xml_error("InternalError"))
    t0 = _now()
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    row = await _row(db_session_factory, media_id)
    # Not destroyed while a copy remains: the transient ladder, at `destroying`.
    assert (row.status, row.attempts) == (MediaStatus.DESTROYING, 1)
    assert row.backed_up_at is not None and set(store.backup) == {_backup_key(media_id)}
    # A rejected credential releases it, unpenalized, still `destroying`.
    store.raise_on["delete_backup"] = _botocore_error(403, operation="DeleteObject", body=_xml_error("AccessDenied"))
    assert await poll_once(db_session_factory, worker, t0 + RETRY_BACKOFF[0]) is Poll.BACKOFF
    row = await _row(db_session_factory, media_id)
    assert (row.status, row.attempts, row.last_error) == (MediaStatus.DESTROYING, 1, ERROR_CREDENTIAL_REJECTED)
    # The retry: the published objects are absent (a success), the backup goes.
    del store.raise_on["delete_backup"]
    assert await poll_once(db_session_factory, worker, t0 + RETRY_BACKOFF[0]) is Poll.PROCESSED
    row = await _row(db_session_factory, media_id)
    assert (row.status, row.backed_up_at) == (MediaStatus.DESTROYED, None)
    assert store.backup == {}


async def test_a_destruction_deletes_the_backup_even_when_the_photo_was_never_stamped(
    client, capsys, db_session_factory, worker, monkeypatch
):
    # A copy the pass wrote whose stamp never landed (a crash between the put
    # and the commit) still goes with the photo: the delete is unconditional,
    # and absent is a success.
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    store.backup[_backup_key(media_id)] = (b"left-by-a-crash", "image/jpeg")
    assert await _mark(db_session_factory, media_id)
    assert await poll_once(db_session_factory, worker) is Poll.PROCESSED
    assert store.backup == {}
    assert await _status(db_session_factory, media_id) is MediaStatus.DESTROYED


async def test_a_photo_ready_before_this_phase_and_destroyed_before_the_pass_leaves_nothing(
    client, capsys, db_session_factory, worker, monkeypatch
):
    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    assert await _mark(db_session_factory, media_id)
    assert await poll_once(db_session_factory, worker) is Poll.PROCESSED
    # The pass never takes a destroyed photo.
    result = await worker_module._backup_pass(db_session_factory, worker)
    assert (result.copied, result.waiting) == (0, 0)
    assert store.backup == {} and "put_backup" not in store.stages()


def test_the_worker_imports_the_backup_calls_from_storage_alone():
    # The one home for R2 access (CK-33): ingest's backup calls ARE storage's.
    assert ingest.put_backup_object is storage.put_backup_object
    assert ingest.delete_backup_object is storage.delete_backup_object
    assert ingest.read_published_object is storage.read_published_object
    assert ingest.backup_key is storage.backup_key


def test_the_api_never_imports_the_backup_bucket():
    # The API's import graph reaches no backup call: `api/media.py` and every
    # router name neither the bucket nor its functions.
    import app.api.media as media_api

    for name in ("backup_key", "put_backup_object", "delete_backup_object", "list_backup_objects"):
        assert not hasattr(media_api, name), name


# --- the verifier's lines (0043) ---------------------------------------------------


async def test_the_verifier_catches_a_stamp_where_no_copy_can_be(client, capsys, db_session_factory, monkeypatch):
    # Each new line red on its plant, then green once the plant is gone.
    from tests.test_destruction import _verifier
    from tests.test_worker import _media

    cast = await _cast(client, capsys, db_session_factory)
    store = FakeStore(monkeypatch)
    media_id = await _ready_photo(db_session_factory, cast, store)
    passed, failed, code, out = _verifier()
    assert (failed, code) == (0, 0), out

    # A photo still in the worker's hands, stamped: no copy can be there yet.
    async with db_session_factory() as db:
        in_flight = _media(UUID(cast.gathering_id), status=MediaStatus.UPLOADED)
        in_flight.backed_up_at = _now()
        db.add(in_flight)
        await db.commit()
        in_flight_id = in_flight.id
    _, failed, code, out = _verifier()
    assert (failed, code) == (1, 1), out
    assert "FAIL  only a ready or destroying photo carries a backup stamp" in out
    async with db_session_factory() as db:
        await db.execute(update(Media).where(Media.id == in_flight_id).values(backed_up_at=None))
        # A copy older than its photo.
        await db.execute(update(Media).where(Media.id == UUID(media_id)).values(backed_up_at=_now() - timedelta(days=400)))
        await db.commit()
    _, failed, code, out = _verifier()
    assert (failed, code) == (1, 1), out
    assert "FAIL  no photo was backed up before it was made" in out
    async with db_session_factory() as db:
        await db.execute(update(Media).where(Media.id == UUID(media_id)).values(backed_up_at=None))
        await db.commit()
    _, failed, code, out = _verifier()
    assert (failed, code) == (0, 0), out
    assert "INFO  ready photos waiting for the backup pass (informational, not an assertion): 1" in out

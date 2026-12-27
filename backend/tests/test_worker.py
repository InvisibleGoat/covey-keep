"""CK-35 — the ingest worker: claim, reclaim, retry, and the permanent
failure — and the config split that lets it boot without the web
credentials. CK-36 — the publish transaction: read, decode, strip, write
three layers, `ready` in one transaction, and the original deleted only
after that commit.

No network anywhere in this file: the worker's four blocking storage calls
are stubbed at `app.services.ingest._head/_read/_put/_delete` (the CK-34
pattern — `FakeStore` below is an in-memory pair of buckets), and the
WorkerSettings under test point at a reserved TLD. Everything else is real:
real rows in the migrated test database, a real `FOR UPDATE SKIP LOCKED`
across two sessions, a real missing column for the schema-not-ready case, a
real subprocess for the boot-with-six-variables case — and a REAL
photograph carrying EXIF GPS (`tests/fixtures/media/gps-oriented.jpg`)
through the real decoder, so the publish tests assert on layers the
pipeline genuinely produced.

The load-bearing pins (the kickoff's list, and what fell out of building it):
- a `pending_upload` row is NEVER claimed — nor a fresh `processing` row, a
  `ready` row, a `failed` row, or an `uploaded` row whose available_at is
  still in the future;
- two workers racing take different rows and never the same one;
- a stalled `processing` row is re-claimed, the abandoned attempt counted,
  and a row abandoned three times is dead-lettered at reclaim;
- a missing object dead-letters on the FIRST attempt (attempts = 1, never
  3), and its original is (harmlessly) deleted after that commit;
- a transient error climbs the ladder (1m, 5m) and dead-letters on the
  third; a rejected credential is a THIRD class that touches the row not
  at all and backs the loop off;
- THE PUBLISH TRANSACTION (CK-36): a present object is read, decoded,
  stripped and rendered; three objects land in the published bucket under
  deterministic keys with the right class and type; the row goes to
  `ready` with three derivative rows and `gatherings.total_bytes` moved by
  their actual sum, in ONE commit; `publication_state` goes `live` in that
  same commit where the gathering resolves open through the publication
  ladder and stays `pending` where it resolves gated (CK-41 — resolved at
  publish time, never snapshotted at intent; a failed row stays pending);
  the reservation releases at `ready` through the one quota path; and the
  original is deleted ONLY AFTER that commit — observed from a second
  session at the moment of the delete; and (CK-70) a JPEG that carries a
  second image — an MPO, the shape phones write for HDR gain maps and
  depth maps, which dead-lettered on the deploy — publishes exactly the
  same way from its primary frame alone, every stored layer single-frame
  and GPS-free;
- a re-processed row does not trip the derivative unique constraint; a
  delete of an absent original is a success; a delete that fails after the
  commit leaves the row `ready`; a claim lost to a reclaim writes nothing;
- an undecodable upload and an oversized one dead-letter on the FIRST
  attempt with the original deleted; a write failure is transient; a
  rejected credential on the write releases the row; an object taken by
  the lifecycle rule between the HEAD and the GET is the permanent case;
- dead-lettering releases the quota reservation through the one quota path;
- a missing-field ValidationError on either settings class never echoes
  the values that were present (hide_input_in_errors — the CK-36 rider);
- the worker retries rather than crash-loops against a schema missing a
  media column;
- WorkerSettings has no field for the upload or serve credential, Settings
  none for the worker's, and the worker's import graph constructs neither
  the web settings nor the web engine — booted for real in a subprocess
  with exactly six variables set.
"""

import asyncio
import io
import logging
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from botocore.parsers import RestXMLParser
from PIL import ExifTags, Image
from pydantic import ValidationError
from sqlalchemy import event, func, select, text, update
from sqlalchemy.exc import ProgrammingError

from app.config import Settings, WorkerSettings, settings
from app.db import engine
from app.models import (
    Account,
    AccountKind,
    Gathering,
    Media,
    MediaDerivative,
    MediaLayer,
    MediaStatus,
    PublicationState,
)
from app.services import destruction, ingest, keeping, storage
from app.services.ingest import (
    ERROR_ABANDONED,
    ERROR_CREDENTIAL_REJECTED,
    ERROR_OBJECT_MISSING,
    MAX_ATTEMPTS,
    RECLAIM_AFTER,
    RETRY_BACKOFF,
    Outcome,
    claim_next,
    handle_claimed,
)
from app.services.processing import (
    STORAGE_CLASS_INFREQUENT_ACCESS,
    STORAGE_CLASS_STANDARD,
    render_layers,
)
from app.services.storage import (
    ServeClient,
    UploadClient,
    WorkerClient,
    head_quarantine_object,
    presign_read,
    presign_upload,
    published_key,
    quarantine_key,
    worker_client,
)
from app import worker as worker_module
from app.worker import (
    IDLE_JITTER,
    IDLE_POLL,
    MISCONFIGURED_BACKOFF,
    SWEEP_BATCH,
    SWEEP_INTERVAL,
    Poll,
    poll_once,
    run,
)
from tests.conftest import TEST_DATABASE_URL
from tests.test_keeping import _mk_account, _mk_gathering

BACKEND_DIR = Path(__file__).resolve().parent.parent
# A child Python's limit is for what HANGS, never for what is slow (CK-107; the
# code root's first Gotcha): at 60 s these two each failed a full run on a
# stalled machine with nothing hung.
SUBPROCESS_LIMIT = 300
MB = 1_000_000

# A real photograph carrying EXIF GPS and an orientation tag (see
# tests/fixtures/media/make_fixtures.py for its provenance).
GPS_PHOTO = (BACKEND_DIR / "tests" / "fixtures" / "media" / "gps-oriented.jpg").read_bytes()
# The same primary frame with a second image appended — a Multi-Picture
# Format JPEG, which Pillow names MPO (CK-70; provenance in the same script).
MPO_PHOTO = (BACKEND_DIR / "tests" / "fixtures" / "media" / "gps-mpo.jpg").read_bytes()

# The worker's seven, and exactly seven, required — on a reserved TLD, so
# nothing here could ever reach a real endpoint. The key id is 32 hex since
# CK-61 (the shape config.py checks at boot — `test-worker-key-id` no longer
# boots) and still a fake; the never-logged pins below name it through this
# constant. SIX until CK-114, which added the backup bucket's NAME: a name
# grants nothing, and the worker token's scope is what reaches the bucket.
WORKER_KEY_ID = "7e5770b3e50000000000000000000003"
WORKER_ENV = {
    "DATABASE_URL": TEST_DATABASE_URL,
    "R2_ENDPOINT_URL": "https://r2.invalid",
    "R2_BUCKET_QUARANTINE": "test-quarantine",
    "R2_BUCKET_PUBLISHED": "test-published",
    "R2_BUCKET_BACKUP": "test-backup",
    "R2_WORKER_ACCESS_KEY_ID": WORKER_KEY_ID,
    "R2_WORKER_SECRET_ACCESS_KEY": "test-worker-secret-never-deployed",
}
SEVEN = frozenset(name.lower() for name in WORKER_ENV)
# The eighth (CK-59): the bin sweep's switch, a boolean with a default —
# NOT in WORKER_ENV, because a worker booted with exactly the seven IS the
# dark sweep, and the boot test below proves it boots that way.
EIGHT = SEVEN | {"sweep_enabled"}
# And the alerts' three since CK-119: a mode with a default, `off`, under
# which the two keys may be empty, so the seven still boot a worker that
# alerts nobody.
ELEVEN = EIGHT | {"alerts_mode", "alerts_public_key", "alerts_private_key"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture
def worker_settings() -> WorkerSettings:
    return WorkerSettings(_env_file=None, **{k.lower(): v for k, v in WORKER_ENV.items()})


@pytest.fixture
def worker(worker_settings) -> WorkerClient:
    return worker_client(worker_settings)


def _media(
    gathering_id,
    *,
    status: MediaStatus,
    size: int = MB,
    created_at: datetime | None = None,
    available_at: datetime | None = None,
    claimed_at: datetime | None = None,
    attempts: int = 0,
    last_error: str | None = None,
) -> Media:
    born = created_at or _now()
    return Media(
        gathering_id=gathering_id,
        guest_name="fixture",
        upload_content_type="image/jpeg",
        upload_size_bytes=size,
        status=status,
        publication_state=PublicationState.PENDING,
        created_at=born,
        # Honest rows: everything past pending_upload carries the stamp (0017).
        uploaded_at=None if status == MediaStatus.PENDING_UPLOAD else born,
        available_at=available_at,
        claimed_at=claimed_at,
        attempts=attempts,
        last_error=last_error,
    )


def _stub_head(monkeypatch, result=None, *, raises: Exception | None = None):
    """The HEAD-only stub (CK-35's tests): the object is absent, or the
    HEAD fails. Reads and writes must not happen on those paths, so they
    are stubbed to fail loudly; the delete after a dead-letter is recorded
    and succeeds."""

    async def fake_head(client, key):
        fake_head.calls.append((client, key))
        if raises is not None:
            raise raises
        return result

    async def never(*args, **kwargs):
        raise AssertionError("no read or write may happen on this path")

    async def fake_delete(client, key):
        fake_head.deletes.append(key)

    async def fake_delete_backup(client, key):
        fake_head.backup_deletes.append(key)

    fake_head.calls = []
    fake_head.deletes = []
    fake_head.backup_deletes = []
    monkeypatch.setattr(ingest, "_head", fake_head)
    monkeypatch.setattr(ingest, "_read", never)
    monkeypatch.setattr(ingest, "_put", never)
    monkeypatch.setattr(ingest, "_delete", fake_delete)
    # No INGEST path may ever delete a published object (CK-54): the
    # destruction ladder is the only caller, and these stubs cover every
    # claim, retry and dead-letter path in this file.
    monkeypatch.setattr(ingest, "_delete_published", never)
    # CK-114: no path these stubs cover writes a backup or reads a published
    # object; a dead-letter's after-commit cleanup deletes any backup an
    # earlier attempt left (absent is success), and is recorded.
    monkeypatch.setattr(ingest, "_put_backup", never, raising=False)
    monkeypatch.setattr(ingest, "_read_published", never, raising=False)
    monkeypatch.setattr(ingest, "_delete_backup", fake_delete_backup, raising=False)
    return fake_head


class FakeStore:
    """Two in-memory buckets behind the four names ingest.py runs off the
    event loop. `raise_on[stage]` makes one stage fail; `on_delete` runs at
    the moment of the delete (to observe the database from a second
    session — the ordering pin)."""

    def __init__(self, monkeypatch, quarantine: dict[str, bytes] | None = None):
        self.quarantine: dict[str, bytes] = dict(quarantine or {})
        self.published: dict[str, tuple[bytes, str, str]] = {}
        self.calls: list[tuple[str, str]] = []
        self.raise_on: dict[str, Exception] = {}
        self.on_delete = None
        # CK-54: the destruction ladder's one storage call, with the same
        # observation hook — it is what the delete-BEFORE-commit ordering
        # pin watches the database through.
        self.on_delete_published = None
        # CK-114: the BACKUP bucket — every photo's print-size copy, written
        # by the worker alone — with an observation hook on each of its two
        # calls (the ordering pins watch the database through them), and the
        # published reads the backup pass makes. `raising=False` because
        # this file's stubs are armed against the code before CK-114 too
        # (the red run).
        self.backup: dict[str, tuple[bytes, str]] = {}
        self.on_put_backup = None
        self.on_delete_backup = None
        monkeypatch.setattr(ingest, "_head", self._head)
        monkeypatch.setattr(ingest, "_read", self._read)
        monkeypatch.setattr(ingest, "_put", self._put)
        monkeypatch.setattr(ingest, "_delete", self._delete)
        monkeypatch.setattr(ingest, "_delete_published", self._delete_published)
        monkeypatch.setattr(ingest, "_put_backup", self._put_backup, raising=False)
        monkeypatch.setattr(ingest, "_delete_backup", self._delete_backup, raising=False)
        monkeypatch.setattr(ingest, "_read_published", self._read_published, raising=False)

    def _maybe_raise(self, stage: str) -> None:
        if stage in self.raise_on:
            raise self.raise_on[stage]

    async def _put_backup(self, client, key, body, content_type):
        self.calls.append(("put_backup", key))
        self._maybe_raise("put_backup")
        self.backup[key] = (body, content_type)
        if self.on_put_backup is not None:
            await self.on_put_backup(key)

    async def _delete_backup(self, client, key):
        self.calls.append(("delete_backup", key))
        if self.on_delete_backup is not None:
            await self.on_delete_backup(key)
        self._maybe_raise("delete_backup")
        self.backup.pop(key, None)

    async def _read_published(self, client, key):
        self.calls.append(("read_published", key))
        self._maybe_raise("read_published")
        if key not in self.published:
            raise _botocore_error(404, operation="GetObject", body=_xml_error("NoSuchKey"))
        return self.published[key][0]

    async def _head(self, client, key):
        self.calls.append(("head", key))
        self._maybe_raise("head")
        data = self.quarantine.get(key)
        return None if data is None else (len(data), "image/jpeg")

    async def _read(self, client, key):
        self.calls.append(("read", key))
        self._maybe_raise("read")
        if key not in self.quarantine:
            raise _client_error("NoSuchKey", 404)
        return self.quarantine[key]

    async def _put(self, client, key, rendition):
        self.calls.append(("put", key))
        self._maybe_raise("put")
        self.published[key] = (rendition.data, rendition.content_type, rendition.storage_class)

    async def _delete(self, client, key):
        self.calls.append(("delete", key))
        if self.on_delete is not None:
            await self.on_delete(key)
        self._maybe_raise("delete")
        self.quarantine.pop(key, None)

    async def _delete_published(self, client, key):
        self.calls.append(("delete_published", key))
        if self.on_delete_published is not None:
            await self.on_delete_published(key)
        self._maybe_raise("delete_published")
        self.published.pop(key, None)

    def stages(self) -> list[str]:
        return [stage for stage, _ in self.calls]


def _client_error(code: str, status: int) -> ClientError:
    # A HAND-BUILT stub with a NAMED code. Every rejected-credential test
    # before CK-61 was written with this, and it is why 451 green tests did
    # not catch the defect: the ingest read path's first store call is a
    # HEAD, a HEAD carries no XML body, and botocore never delivers a named
    # code from it — so the stub encoded the same assumption as the code
    # under test. Use _botocore_error below for anything that classifies an
    # exception; keep this for stages where the code itself is the subject.
    return ClientError(
        {"Error": {"Code": code, "Message": "stub"}, "ResponseMetadata": {"HTTPStatusCode": status}},
        "HeadObject",
    )


def _botocore_error(status: int, *, body: bytes = b"", operation: str = "HeadObject") -> ClientError:
    """A ClientError in the shape botocore ACTUALLY raises (CK-61) — built by
    running botocore's own REST-XML parser over a raw response, never by
    hand. A bodiless response (every HEAD; any response without XML)
    parses to `Error.Code` = the bare status as a string ('401', '404');
    an XML body parses to its named <Code>. `ResponseMetadata.HTTPStatusCode`
    rides both. This is what (gv) measured on the deploy against one
    rejected credential: head_object -> '401', get_object -> 'Unauthorized'."""
    parsed = RestXMLParser().parse(
        {"status_code": status, "headers": {}, "body": body, "context": {}}, None
    )
    return ClientError(parsed, operation)


def _xml_error(code: str) -> bytes:
    """The body a GET/PUT/DELETE carries when the store names its error."""
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        f"<Error><Code>{code}</Code><Message>stub</Message></Error>"
    ).encode()


async def _row(db_session_factory, media_id) -> Media:
    async with db_session_factory() as db:
        return await db.get(Media, media_id)


async def _uploaded_row(db_session_factory, **overrides) -> Media:
    """One claimable row on a fresh gathering, committed."""
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        row = _media(gathering.id, status=MediaStatus.UPLOADED, **overrides)
        db.add(row)
        await db.commit()
        return row


# --- the config split (step 1) ------------------------------------------------


def test_worker_settings_expose_no_web_credential_and_settings_no_worker_credential(monkeypatch):
    # Structural, on the field lists: the worker cannot reach R2_UPLOAD_* or
    # R2_SERVE_* even by mistake, and the web service cannot reach
    # R2_WORKER_* — neither class has the field. ELEVEN fields since CK-119:
    # the seven required (the backup bucket's name the seventh, CK-114),
    # `sweep_enabled` — the bin sweep's switch, a boolean that grants no
    # powers and defaults OFF, so the sweep ships dark — and the alerts'
    # three, off by default. THE PIN MOVED at CK-119, on purpose: the
    # alerts' private key IS a power, one of the worker's own, and the split
    # is held the other way for it — the web service has no field for it. The
    # rule in the loop below is untouched and still holds over every field.
    assert set(WorkerSettings.model_fields) == ELEVEN
    assert WorkerSettings.model_fields["sweep_enabled"].default is False
    assert WorkerSettings.model_fields["alerts_mode"].default == Settings.model_fields["alerts_mode"].default == "off"
    assert "alerts_private_key" not in Settings.model_fields
    for name in WorkerSettings.model_fields:
        assert "upload" not in name and "serve" not in name and "session" not in name, name
    assert not any("worker" in name for name in Settings.model_fields)

    # Even with the web credentials IN the worker's environment, the worker
    # settings carry nothing of them (extra="ignore" — the value is unread).
    for name in ("R2_UPLOAD_ACCESS_KEY_ID", "R2_SERVE_ACCESS_KEY_ID", "SESSION_SECRET"):
        monkeypatch.setenv(name, "would-be-a-leak")
    for name, value in WORKER_ENV.items():
        monkeypatch.setenv(name, value)
    built = WorkerSettings(_env_file=None)
    assert not hasattr(built, "r2_upload_access_key_id")
    assert not hasattr(built, "r2_serve_access_key_id")
    assert not hasattr(built, "session_secret")
    assert built.r2_worker_access_key_id == WORKER_KEY_ID
    # Render's bare scheme is normalised exactly as the web settings do it.
    assert built.database_url.startswith("postgresql+asyncpg://")


_HEX32 = "0123456789abcdef0123456789abcdef"


@pytest.mark.parametrize(
    "build, field",
    [
        (lambda **kw: Settings(_env_file=None, **kw), "r2_upload_access_key_id"),
        (lambda **kw: Settings(_env_file=None, **kw), "r2_serve_access_key_id"),
        (lambda **kw: WorkerSettings(_env_file=None, **kw), "r2_worker_access_key_id"),
    ],
    ids=["upload", "serve", "worker"],
)
def test_an_access_key_id_is_32_hex_at_boot_on_all_three_fields(monkeypatch, build, field):
    """CK-61's other half. (gv)'s first run appended a character to the
    worker's key id: R2 length-validates before it authenticates, so the
    request was MALFORMED (InvalidArgument / 400) rather than the credential
    WRONG, the classifier correctly did not fire, and the row climbed the
    transient ladder toward the dead-letter the third class exists to
    prevent. The wrong-length id is caught here instead — at boot, in front
    of whoever deployed, on all three ids (the web pair mint presigned
    URLs: a malformed one there fails a person's upload rather than the
    queue). The secret's shape is unmeasured and deliberately unchecked."""
    for name, value in WORKER_ENV.items():
        monkeypatch.setenv(name, value)
    # The shape, either case: constructs, the value kept as given.
    assert getattr(build(**{field: _HEX32}), field) == _HEX32
    assert getattr(build(**{field: _HEX32.upper()}), field) == _HEX32.upper()
    # Not the shape: refused at construction, the field named, the shape and
    # the length said, and the value never echoed (the CK-36 rider's rule,
    # kept by the validator's own message as well as by hide_input_in_errors).
    for bad, why in (
        (_HEX32[:-1], "31 characters"),
        (_HEX32 + "a", "33 characters"),
        ("g" + _HEX32[1:], "32 characters, one of them not hexadecimal"),
        (_HEX32[:-1] + " ", "a stray space: 32 characters, not all hexadecimal"),
    ):
        with pytest.raises(ValidationError) as excinfo:
            build(**{field: bad})
        assert [tuple(err["loc"]) for err in excinfo.value.errors()] == [(field,)], why
        rendered = str(excinfo.value) + repr(excinfo.value)
        assert field in rendered and "32 hexadecimal" in rendered, why
        assert str(len(bad)) in rendered, why
        assert bad not in rendered and "input_value" not in rendered, why
    # The SECRET is not shape-checked — deliberately, and pinned so a later
    # "consistency" edit cannot guess a constraint nothing has measured.
    secret_field = field.replace("access_key_id", "secret_access_key")
    built = build(**{secret_field: "not-hex-and-not-32-and-still-accepted"})
    assert getattr(built, secret_field) == "not-hex-and-not-32-and-still-accepted"


def test_worker_settings_are_required_with_no_default(monkeypatch):
    # The web Settings' own rule: an empty value can only mean misconfigured,
    # and it fails at boot naming every missing field.
    for name in WORKER_ENV:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError) as excinfo:
        WorkerSettings(_env_file=None)
    missing = {tuple(err["loc"])[0] for err in excinfo.value.errors() if err["type"] == "missing"}
    assert missing == SEVEN


def test_a_missing_field_error_never_echoes_the_values_that_were_present(monkeypatch):
    """The CK-36 rider. Pydantic's missing-field ValidationError renders
    `input_value=<the raw dict>` — every variable that WAS set — and a
    deploy log is where it lands; CK-33's first deploy printed 22 hex
    characters of a live credential's tail that way. hide_input_in_errors
    on both classes; the field is still named."""
    secret = "sk-would-be-in-a-deploy-log-315f563a948a5de1c631c6"
    for name in WORKER_ENV:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError) as excinfo:
        WorkerSettings(
            _env_file=None,
            database_url=f"postgresql://covey:{secret}@db.internal/covey",
            r2_worker_secret_access_key=secret,
        )
    rendered = str(excinfo.value) + repr(excinfo.value)
    assert secret not in rendered
    assert "db.internal" not in rendered
    assert "input_value" not in rendered
    assert "r2_worker_access_key_id" in rendered  # the missing field is still named

    monkeypatch.delenv("API_BASE_URL", raising=False)
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, session_secret=secret)
    rendered = str(excinfo.value) + repr(excinfo.value)
    assert secret not in rendered
    assert "input_value" not in rendered
    assert "api_base_url" in rendered


def test_worker_boots_with_only_its_seven_variables():
    """The kickoff's hard gate, run for real: a fresh interpreter with exactly
    the seven worker variables (six until CK-114 named the backup bucket) —
    no SESSION_SECRET, no R2_UPLOAD_*, no R2_SERVE_* — imports the worker
    without constructing the web Settings or the web engine, and `--once`
    boots, polls the (empty) test database, and exits 0. If the worker ever
    needs a web value, this fails."""
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(WORKER_ENV)

    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, app.config, app.worker; "
            "print('settings' in vars(app.config), 'app.db' in sys.modules)",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_LIMIT,
    )
    assert probe.returncode == 0, probe.stderr
    assert probe.stdout.split() == ["False", "False"], probe.stdout

    boot = subprocess.run(
        [sys.executable, "-m", "app.worker", "--once"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert boot.returncode == 0, boot.stdout + boot.stderr
    assert "ingest worker starting" in boot.stdout
    assert "ingest worker stopped" in boot.stdout
    # Buckets are logged; the key id and the secret never are.
    assert "test-quarantine" in boot.stdout
    for secret in (WORKER_KEY_ID, "test-worker-secret-never-deployed"):
        assert secret not in boot.stdout + boot.stderr


def test_the_web_settings_are_still_required_at_the_web_services_boot():
    # The lazy singleton changed WHEN the web Settings are built, never
    # WHETHER: a fresh interpreter importing the web app with the web
    # surface absent still fails at import naming the missing fields.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(WORKER_ENV)  # the worker's seven are not enough for the web service
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.config import Settings\n"
            "try:\n"
            "    Settings(_env_file=None)\n"
            "except Exception as exc:\n"
            "    print(type(exc).__name__)\n",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_LIMIT,
    )
    assert probe.returncode == 0, probe.stderr
    assert probe.stdout.strip() == "ValidationError"


# --- the third client type ---------------------------------------------------


def test_worker_client_is_a_third_type_that_presigns_nothing(worker, worker_settings):
    assert isinstance(worker, WorkerClient)
    assert not isinstance(worker, (UploadClient, ServeClient))
    assert worker.quarantine_bucket == "test-quarantine"
    assert worker.published_bucket == "test-published"
    # The worker has no caller to authorise and never mints a URL: both
    # presign functions refuse it as a TypeError, the CK-33 shape.
    with pytest.raises(TypeError, match="UploadClient"):
        presign_upload(worker, key="k", content_length=1, content_type="image/jpeg")
    with pytest.raises(TypeError, match="ServeClient"):
        presign_read(worker, key="k")
    # The serve credential is still refused on quarantine, as it always was.
    with pytest.raises(TypeError, match="UploadClient"):
        head_quarantine_object(storage.serve_client(settings), key="k")
    # The web Settings cannot build a worker client — they have no field for it.
    with pytest.raises(TypeError, match="WorkerSettings"):
        worker_client(settings)  # type: ignore[arg-type]
    # No module-level default of ANY of the three types.
    for name in dir(storage):
        value = getattr(storage, name)
        assert not isinstance(value, (UploadClient, ServeClient, WorkerClient)), name
    # The repr shows buckets and never a key id or the endpoint.
    shown = repr(worker)
    assert "test-quarantine" in shown and "test-published" in shown
    assert WORKER_KEY_ID not in shown and "r2.invalid" not in shown


def test_the_records_numbers_and_that_the_release_branch_is_gone():
    assert RECLAIM_AFTER == timedelta(minutes=15)
    assert MAX_ATTEMPTS == 3
    assert RETRY_BACKOFF == (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
    assert IDLE_POLL == 5.0
    # CK-35's scaffolding — "object present, no processor, release for an
    # hour" — had a stated expiry, and this is it: no constant, no outcome,
    # no branch. A present object is processed.
    assert "NO_PROCESSOR_RECHECK" not in vars(ingest)
    assert not hasattr(Outcome, "RELEASED")
    assert Outcome.READY.value == "ready"
    # And the worker now deletes — through the one storage module, after
    # a commit (the ordering tests below), never anywhere else.
    assert ingest.delete_quarantine_object is storage.delete_quarantine_object
    assert ingest.read_quarantine_object is storage.read_quarantine_object
    assert ingest.put_published_object is storage.put_published_object


# --- claim -----------------------------------------------------------------------


async def test_pending_upload_rows_are_never_claimed(db_session_factory):
    now = _now()
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        rows = {
            "pending_no_available": _media(gathering.id, status=MediaStatus.PENDING_UPLOAD),
            "pending_available": _media(
                gathering.id, status=MediaStatus.PENDING_UPLOAD, available_at=now - timedelta(hours=1)
            ),
            "fresh_processing": _media(
                gathering.id, status=MediaStatus.PROCESSING, claimed_at=now - timedelta(minutes=1)
            ),
            "ready": _media(gathering.id, status=MediaStatus.READY),
            "failed": _media(gathering.id, status=MediaStatus.FAILED, last_error="fixture"),
            "uploaded_later": _media(
                gathering.id, status=MediaStatus.UPLOADED, available_at=now + timedelta(hours=1)
            ),
        }
        db.add_all(rows.values())
        await db.commit()
        before = {name: (r.status, r.claimed_at, r.attempts) for name, r in rows.items()}
        ids = {name: r.id for name, r in rows.items()}

    async with db_session_factory() as db:
        assert await claim_next(db, now) is None
        await db.commit()

    # Then one claimable row, and only it is taken.
    async with db_session_factory() as db:
        claimable = _media(gathering.id, status=MediaStatus.UPLOADED, available_at=now)
        db.add(claimable)
        await db.commit()
        claimable_id = claimable.id
    async with db_session_factory() as db:
        claimed = await claim_next(db, now)
        assert claimed is not None and claimed.id == claimable_id
        await db.commit()

    async with db_session_factory() as db:
        for name, media_id in ids.items():
            row = await db.get(Media, media_id)
            assert (row.status, row.claimed_at, row.attempts) == before[name], name


async def test_claim_takes_the_oldest_claimable_row_and_stamps_it(db_session_factory):
    now = _now()
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        newer = _media(gathering.id, status=MediaStatus.UPLOADED, created_at=now - timedelta(minutes=1), available_at=now)
        # Oldest first — and `available_at IS NULL` counts as claimable.
        older = _media(gathering.id, status=MediaStatus.UPLOADED, created_at=now - timedelta(minutes=2))
        db.add_all([newer, older])
        await db.commit()
        older_id, newer_id = older.id, newer.id

    async with db_session_factory() as db:
        claimed = await claim_next(db, now)
        await db.commit()
    assert claimed.id == older_id
    assert claimed.status == MediaStatus.PROCESSING
    assert claimed.claimed_at == now
    assert claimed.attempts == 0  # a fresh claim counts nothing
    row = await _row(db_session_factory, older_id)
    assert (row.status, row.claimed_at, row.attempts) == (MediaStatus.PROCESSING, now, 0)
    assert (await _row(db_session_factory, newer_id)).status == MediaStatus.UPLOADED


async def test_two_workers_racing_claim_different_rows(db_session_factory):
    # SKIP LOCKED is the whole reason two workers can share one queue: the
    # second claim, made while the first's transaction still holds its row,
    # takes the OTHER row; a third finds nothing.
    now = _now()
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        first = _media(gathering.id, status=MediaStatus.UPLOADED, created_at=now - timedelta(minutes=2))
        second = _media(gathering.id, status=MediaStatus.UPLOADED, created_at=now - timedelta(minutes=1))
        db.add_all([first, second])
        await db.commit()
        first_id, second_id = first.id, second.id

    async with db_session_factory() as a, db_session_factory() as b, db_session_factory() as c:
        claimed_a = await claim_next(a, now)
        claimed_b = await claim_next(b, now)
        claimed_c = await claim_next(c, now)
        assert claimed_a.id == first_id
        assert claimed_b.id == second_id
        assert claimed_c is None
        await a.commit()
        await b.commit()
        await c.commit()

    for media_id in (first_id, second_id):
        row = await _row(db_session_factory, media_id)
        assert row.status == MediaStatus.PROCESSING and row.claimed_at == now


# --- reclaim -------------------------------------------------------------------


async def test_a_stalled_processing_row_is_reclaimed_and_the_abandoned_attempt_counted(
    db_session_factory,
):
    now = _now()
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        recent = _media(
            gathering.id, status=MediaStatus.PROCESSING, claimed_at=now - RECLAIM_AFTER + timedelta(minutes=1)
        )
        db.add(recent)
        await db.commit()
        recent_id = recent.id
    # Fourteen minutes in: a worker may still be on it.
    async with db_session_factory() as db:
        assert await claim_next(db, now) is None
        await db.commit()

    async with db_session_factory() as db:
        stalled = _media(
            gathering.id, status=MediaStatus.PROCESSING, claimed_at=now - RECLAIM_AFTER - timedelta(minutes=1)
        )
        db.add(stalled)
        await db.commit()
        stalled_id = stalled.id
    # Sixteen minutes in: the deploy killed that worker (record §8). A
    # RE-CLAIM — the same row, its provenance intact — with the abandoned
    # attempt counted.
    async with db_session_factory() as db:
        claimed = await claim_next(db, now)
        await db.commit()
    assert claimed.id == stalled_id
    row = await _row(db_session_factory, stalled_id)
    assert row.status == MediaStatus.PROCESSING
    assert row.claimed_at == now
    assert row.attempts == 1
    assert (await _row(db_session_factory, recent_id)).attempts == 0


async def test_a_row_abandoned_three_times_is_dead_lettered_at_reclaim(db_session_factory):
    # Two attempts already counted, the third claim stalled: a row that
    # keeps killing the worker must not get a fourth run — that is a crash
    # loop by another name.
    now = _now()
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        row = _media(
            gathering.id,
            status=MediaStatus.PROCESSING,
            claimed_at=now - RECLAIM_AFTER - timedelta(minutes=1),
            attempts=MAX_ATTEMPTS - 1,
        )
        db.add(row)
        await db.commit()
        media_id = row.id
    async with db_session_factory() as db:
        claimed = await claim_next(db, now)
        await db.commit()
    assert claimed.id == media_id
    row = await _row(db_session_factory, media_id)
    assert row.status == MediaStatus.FAILED
    assert row.attempts == MAX_ATTEMPTS
    assert row.claimed_at is None
    assert row.last_error == ERROR_ABANDONED
    # The loop reports it as work done, not as a row to handle: nothing is
    # claimable afterwards.
    async with db_session_factory() as db:
        assert await claim_next(db, now) is None
        await db.commit()


# --- the outcomes: missing, present, transient, rejected credential, lost ----


async def test_a_missing_object_dead_letters_on_the_first_attempt(db_session_factory, worker, monkeypatch):
    """The two orphaned deployed rows' case: `uploaded`, object gone by the
    24-hour rule. PERMANENT — attempts = 1, never 3."""
    head = _stub_head(monkeypatch, None)
    row = await _uploaded_row(db_session_factory, size=2048)
    gathering_id = row.gathering_id

    assert await poll_once(db_session_factory, worker, _now()) is Poll.PROCESSED
    assert head.calls == [(worker, quarantine_key(row.id))]

    async with db_session_factory() as db:
        row = await db.get(Media, row.id)
        assert row.status == MediaStatus.FAILED
        assert row.attempts == 1
        assert row.claimed_at is None
        assert "quarantine object missing" in row.last_error
        assert "24-hour" in row.last_error
        # Operator terms only: no key id, no URL, no key.
        for never in (WORKER_KEY_ID, "X-Amz", "uploads/"):
            assert never not in row.last_error
        # Nothing else moved — processing is not publishing, and neither is
        # failing.
        assert row.publication_state == PublicationState.PENDING
        gathering = await db.get(Gathering, gathering_id)
        assert (gathering.total_bytes, gathering.photo_count) == (0, 0)
        assert await db.scalar(select(func.count()).select_from(MediaDerivative)) == 0
    # Dead-lettered rows are never claimed again.
    assert await poll_once(db_session_factory, worker, _now()) is Poll.IDLE
    assert len(head.calls) == 1
    # The dead-letter's object deletion (record §6.2, "at that moment"):
    # issued after the commit; against an absent object it is a success.
    assert head.deletes == [quarantine_key(row.id)]
    # And any backup an earlier attempt may have left goes the same way,
    # after the same commit (CK-114): a failed row keeps no backup.
    assert head.backup_deletes == [storage.backup_key(row.id)]


# --- the publish transaction (CK-36) ---------------------------------------------


async def _ready_state(db_session_factory, media_id):
    async with db_session_factory() as db:
        row = await db.get(Media, media_id)
        derivatives = (
            await db.execute(
                select(MediaDerivative).where(MediaDerivative.media_id == media_id).order_by(MediaDerivative.layer)
            )
        ).scalars().all()
        gathering = await db.get(Gathering, row.gathering_id)
        return row, derivatives, gathering


async def test_a_present_photograph_is_processed_and_published_in_one_transaction(
    db_session_factory, worker, monkeypatch
):
    """The crux (ingest.py PUBLISH; record §8): the REAL GPS-bearing fixture
    goes through the real decoder; three objects land in the published
    bucket under deterministic keys with the class and type per layer; the
    row goes to `ready` with three derivative rows and total_bytes moved by
    their ACTUAL sum in one commit; `publication_state` is untouched; and
    none of the three stored layers carries the GPS the original did."""
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    assert dict(Image.open(io.BytesIO(GPS_PHOTO)).getexif().get_ifd(ExifTags.IFD.GPSInfo))  # the subject has GPS

    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED

    # The store: three objects in published, keyed by (id, layer); the
    # original gone from quarantine; the order read -> put x3 -> delete.
    keys = {layer: published_key(row.id, layer) for layer in MediaLayer}
    assert set(store.published) == set(keys.values())
    assert store.quarantine == {}
    # CK-114: the backup of the archival layer is the fourth write, before
    # `ready`, and the original goes only after the commit, as before.
    assert store.stages() == ["head", "read", "put", "put", "put", "put_backup", "delete"]
    assert store.published[keys[MediaLayer.ARCHIVAL]][1:] == ("image/jpeg", STORAGE_CLASS_INFREQUENT_ACCESS)
    assert store.published[keys[MediaLayer.WEB]][1:] == ("image/webp", STORAGE_CLASS_STANDARD)
    assert store.published[keys[MediaLayer.THUMBNAIL]][1:] == ("image/webp", STORAGE_CLASS_STANDARD)
    for data, _, _ in store.published.values():
        image = Image.open(io.BytesIO(data))
        assert dict(image.getexif()) == {}  # no GPS, no orientation, nothing
        assert image.size == (64, 96)  # upright: the orientation was applied
        assert b"Exif\x00\x00" not in data and b"EXIF" not in data

    # The database: one transaction's worth of consequences.
    row, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert row.status == MediaStatus.READY
    assert row.claimed_at is None
    assert row.last_error is None
    # The attempt that succeeded is counted, and a terminal row carries no
    # deferral (CK-37): the row says what the log line says.
    assert row.attempts == 1
    assert row.available_at is None
    # Processing is not publishing — but the gate is applied in this same
    # transaction (CK-41): the fixture gathering is groupless, hostless and
    # privately joined, so it resolves open and the row goes `live` here.
    # (Until 0019 this read `pending`; the gated case is pinned below.)
    assert row.publication_state == PublicationState.LIVE
    assert [d.layer for d in derivatives] == [MediaLayer.ARCHIVAL, MediaLayer.WEB, MediaLayer.THUMBNAIL]
    for derivative in derivatives:
        stored, content_type, storage_class = store.published[derivative.storage_key]
        assert derivative.storage_key == keys[derivative.layer]
        assert derivative.size_bytes == len(stored)
        assert derivative.content_type == content_type
        assert derivative.storage_class == storage_class
        assert derivative.last_accessed is None
    assert gathering.total_bytes == sum(d.size_bytes for d in derivatives) > 0
    # total_bytes moved by the ACTUAL stored sum, not the declared upload
    # size — the reservation over-counts in the safe direction.
    assert gathering.total_bytes != row.upload_size_bytes
    # And the photograph count by exactly one, in the same statement
    # (CK-51a, 0024) - read by nothing yet; tests/test_photo_count.py pins
    # the one-statement shape and the second-session view.
    assert gathering.photo_count == 1
    # A ready row is never claimed again.
    assert await poll_once(db_session_factory, worker, t0 + timedelta(hours=1)) is Poll.IDLE


async def test_a_jpeg_carrying_a_second_image_is_published_from_its_primary_frame_alone(
    db_session_factory, worker, monkeypatch
):
    """CK-70 — the deploy finding, end to end: an ordinary phone JPEG whose
    file carries a second image (an HDR gain map, a portrait depth map —
    Pillow names the file MPO) dead-lettered as an unsupported format. The
    MPO fixture goes through the real decoder exactly as the JPEG fixture
    does above: the row reaches `ready` with three derivative rows, and
    every stored layer is single-frame, carries no MPF marker and no GPS,
    and is upright. Nothing of the second image is stored."""
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(MPO_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): MPO_PHOTO})
    subject = Image.open(io.BytesIO(MPO_PHOTO))
    assert subject.format == "MPO" and subject.n_frames == 2  # the subject is the deploy's shape
    assert dict(subject.getexif().get_ifd(ExifTags.IFD.GPSInfo))  # and it has GPS

    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED

    keys = {layer: published_key(row.id, layer) for layer in MediaLayer}
    assert set(store.published) == set(keys.values())
    assert store.quarantine == {}
    # CK-114: the backup of the archival layer is the fourth write, before
    # `ready`, and the original goes only after the commit, as before.
    assert store.stages() == ["head", "read", "put", "put", "put", "put_backup", "delete"]
    for data, _, _ in store.published.values():
        image = Image.open(io.BytesIO(data))
        assert image.format in ("JPEG", "WEBP")  # the layer's format, never MPO
        assert getattr(image, "n_frames", 1) == 1
        assert b"MPF\x00" not in data
        assert dict(image.getexif()) == {}  # no GPS, no orientation, nothing
        assert image.size == (64, 96)  # upright: the primary frame's orientation was applied
        assert b"Exif\x00\x00" not in data and b"EXIF" not in data

    row, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert row.status == MediaStatus.READY
    assert row.attempts == 1
    assert row.last_error is None
    assert row.available_at is None
    assert row.publication_state == PublicationState.LIVE
    assert [d.layer for d in derivatives] == [MediaLayer.ARCHIVAL, MediaLayer.WEB, MediaLayer.THUMBNAIL]
    for derivative in derivatives:
        assert derivative.size_bytes == len(store.published[derivative.storage_key][0])
    assert gathering.total_bytes == sum(d.size_bytes for d in derivatives) > 0
    assert gathering.photo_count == 1


async def test_the_original_is_deleted_only_after_the_ready_transaction_has_committed(
    db_session_factory, worker, monkeypatch
):
    """The whole of the phase's data-handling in one assertion: at the
    moment the delete is issued, a SECOND session already sees the row
    `ready` with its three rows and the bytes moved. A crash before the
    delete costs a lingering original the lifecycle rule takes; the other
    order would cost the photograph."""
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    seen: list[tuple] = []

    async def observe(key):
        r, derivatives, gathering = await _ready_state(db_session_factory, row.id)
        seen.append((key, r.status, len(derivatives), gathering.total_bytes, gathering.photo_count))

    store.on_delete = observe
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert len(seen) == 1
    key, status, derivative_count, total_bytes, photo_count = seen[0]
    assert key == quarantine_key(row.id)
    assert status == MediaStatus.READY
    assert derivative_count == 3
    assert total_bytes > 0
    # The count is committed in the same instant as the bytes (CK-51a).
    assert photo_count == 1


async def test_a_reprocessed_row_does_not_trip_the_derivative_unique_constraint(
    db_session_factory, worker, monkeypatch
):
    """Derivative rows already present under a row that is claimable again
    (a re-queued photograph; or any future path that lands rows without
    the rung) must not turn the ready transaction into an IntegrityError
    dead-letter that reads as a decode bug. Step 4 replaces them."""
    t0 = _now()
    stale = t0 - RECLAIM_AFTER - timedelta(minutes=1)
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        row = _media(gathering.id, status=MediaStatus.PROCESSING, size=len(GPS_PHOTO), claimed_at=stale)
        db.add(row)
        await db.flush()
        for layer in MediaLayer:
            db.add(
                MediaDerivative(
                    media_id=row.id,
                    layer=layer,
                    storage_key=published_key(row.id, layer),
                    content_type="image/x-earlier-attempt",
                    size_bytes=1,
                    storage_class="STANDARD",
                )
            )
        await db.commit()
        media_id, gathering_id = row.id, gathering.id
    store = FakeStore(monkeypatch, {quarantine_key(media_id): GPS_PHOTO})

    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    row, derivatives, gathering = await _ready_state(db_session_factory, media_id)
    assert row.status == MediaStatus.READY
    # The abandoned claim counted at reclaim, plus the attempt that
    # succeeded (CK-37): "attempt 2" in the log, 2 on the row.
    assert row.attempts == 2
    assert len(derivatives) == 3
    assert {d.content_type for d in derivatives} == {"image/jpeg", "image/webp"}
    assert gathering.total_bytes == sum(d.size_bytes for d in derivatives)
    # One publish, one photograph - the earlier attempt's rows never
    # reached `ready`, so nothing was counted before (CK-51a).
    assert gathering.photo_count == 1
    assert set(store.published) == {published_key(media_id, layer) for layer in MediaLayer}


async def test_deleting_an_absent_original_is_a_success(db_session_factory, worker, monkeypatch, caplog):
    # Two live workers for ~61 seconds on every deploy: a predecessor's
    # delete may land first. The row is ready either way.
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})

    async def vanish(key):
        store.quarantine.pop(key, None)  # gone before our delete lands

    store.on_delete = vanish
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    row, derivatives, _ = await _ready_state(db_session_factory, row.id)
    assert row.status == MediaStatus.READY and len(derivatives) == 3
    assert "quarantine original deleted" in caplog.text
    assert "could not be deleted" not in caplog.text


async def test_a_delete_that_fails_after_the_commit_leaves_the_row_ready(
    db_session_factory, worker, monkeypatch, caplog
):
    # The photograph is published; the original lingers for the lifecycle
    # rule. Never a failure of the row, never a retry of the publish.
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    store.raise_on["delete"] = EndpointConnectionError(endpoint_url="https://r2.invalid")
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    row, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert row.status == MediaStatus.READY
    assert row.attempts == 1 and row.last_error is None
    assert len(derivatives) == 3 and gathering.total_bytes > 0
    assert "could not be deleted" in caplog.text and "24-hour lifecycle" in caplog.text
    assert "r2.invalid" not in caplog.text
    assert await poll_once(db_session_factory, worker, t0 + timedelta(hours=1)) is Poll.IDLE


async def test_the_reservation_releases_at_ready_and_photo_count_takes_over(
    db_session_factory, worker, monkeypatch
):
    """The baton keeping.py already holds (`ready` is outside
    IN_FLIGHT_STATUSES), verified and not rebuilt — in PHOTOGRAPHS since
    CK-51b: before, the account's usage is ONE (the in-flight row); after,
    it is ONE (photo_count took over) — the same number on purpose, because
    a photograph is 1 whatever it declared and whatever it stored. The
    bytes still move beside it, on the gathering, for the monitor."""
    declared = 4 * MB
    async with db_session_factory() as db:
        keeper = await _mk_account(db)
        gathering = await _mk_gathering(db, host_account_id=keeper.id)
        await keeping.keep(db, keeper, gathering)
        row = _media(gathering.id, status=MediaStatus.UPLOADED, size=declared, available_at=_now())
        db.add(row)
        await db.commit()
        keeper_id, media_id = keeper.id, row.id
    FakeStore(monkeypatch, {quarantine_key(media_id): GPS_PHOTO})

    async with db_session_factory() as db:
        assert await keeping.account_usage(db, await db.get(Account, keeper_id)) == 1
    assert await poll_once(db_session_factory, worker, _now()) is Poll.PROCESSED
    _, derivatives, gathering = await _ready_state(db_session_factory, media_id)
    stored = sum(d.size_bytes for d in derivatives)
    async with db_session_factory() as db:
        assert await keeping.account_usage(db, await db.get(Account, keeper_id)) == 1
    assert gathering.photo_count == 1
    assert 0 < stored < declared
    assert gathering.total_bytes == stored


async def test_the_monitor_logs_charged_against_stored_at_ready_and_on_no_other_path(
    db_session_factory, worker, monkeypatch, caplog
):
    """THE MONITOR (CK-51b; the currency record §5) — one INFO line at the
    publish UPDATE: the charged unit (1), the three layers' ACTUAL stored
    bytes, PHOTOGRAPH_BYTES and their ratio. The first comparison of charged
    against stored the system has ever had, and PHOTOGRAPH_BYTES's one
    runtime use. Byte counts and a row id only — never a URL, a key or the
    endpoint. And on a dead-letter path there is no charge, so no line."""
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    with caplog.at_level(logging.INFO, logger="covey-keep.ingest"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    _, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    stored = sum(d.size_bytes for d in derivatives)
    lines = [r for r in caplog.records if r.name == "covey-keep.ingest"]
    assert len(lines) == 1
    line = lines[0].getMessage()
    assert line == (
        f"media {row.id}: charged 1 photograph; stored {stored} bytes against "
        f"{keeping.PHOTOGRAPH_BYTES} modeled ({stored / keeping.PHOTOGRAPH_BYTES:.2f}x)"
    )
    assert gathering.photo_count == 1 and gathering.total_bytes == stored
    for forbidden in ("r2.invalid", "uploads/", "media/", "http"):
        assert forbidden not in line, forbidden

    # A dead-letter charges nothing and logs no monitor line.
    caplog.clear()
    _stub_head(monkeypatch, None)
    await _uploaded_row(db_session_factory, available_at=t0)
    with caplog.at_level(logging.INFO, logger="covey-keep.ingest"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert [r for r in caplog.records if r.name == "covey-keep.ingest"] == []


async def test_an_undecodable_upload_dead_letters_on_the_first_attempt_and_its_original_goes(
    db_session_factory, worker, monkeypatch
):
    # A renamed .mov: passes the advisory allowlist, fails here, once.
    mov = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  " + bytes(300)
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(mov), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): mov})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert r.status == MediaStatus.FAILED
    assert r.attempts == 1
    assert r.claimed_at is None
    assert "could not process the upload as a photograph" in r.last_error
    assert "UnidentifiedImageError" in r.last_error and "(permanent)" in r.last_error
    for never in (WORKER_KEY_ID, "X-Amz", "uploads/", "ftyp"):
        assert never not in r.last_error
    assert derivatives == [] and gathering.total_bytes == 0
    assert store.published == {}
    assert store.quarantine == {}  # deleted after the dead-letter committed
    # CK-114: after the dead-letter committed, any backup goes too.
    assert store.stages() == ["head", "read", "delete", "delete_backup"]
    assert await poll_once(db_session_factory, worker, t0 + timedelta(hours=1)) is Poll.IDLE


async def test_an_oversized_image_dead_letters_on_the_first_attempt(db_session_factory, worker, monkeypatch):
    # 50.4 megapixels in a 20 KB file — the byte cap bounds nothing, the
    # pixel guard refuses from the header, permanently (never the ladder:
    # a row that kept killing the worker would be the crash loop by another
    # name that reclaim only counts its way out of).
    buffer = io.BytesIO()
    Image.new("1", (7100, 7100), 1).save(buffer, "PNG")
    bomb = buffer.getvalue()
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(bomb), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): bomb})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, derivatives, _ = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.attempts) == (MediaStatus.FAILED, 1)
    assert "50 megapixel" in r.last_error and "(permanent)" in r.last_error
    assert derivatives == [] and store.published == {} and store.quarantine == {}


async def test_an_object_taken_between_the_head_and_the_read_is_the_permanent_case(
    db_session_factory, worker, monkeypatch
):
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    store.raise_on["read"] = _client_error("NoSuchKey", 404)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, _, _ = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.attempts, r.last_error) == (MediaStatus.FAILED, 1, ERROR_OBJECT_MISSING)


async def test_a_write_failure_is_transient_and_the_retry_rewrites_all_three(
    db_session_factory, worker, monkeypatch
):
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    store.raise_on["put"] = _client_error("InternalError", 500)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at) == (MediaStatus.UPLOADED, 1, None)
    assert r.available_at == t0 + RETRY_BACKOFF[0]
    assert "write: ClientError (InternalError)" in r.last_error
    assert derivatives == [] and gathering.total_bytes == 0
    assert quarantine_key(row.id) in store.quarantine  # nothing deleted on a retry

    # The store recovers: the retry writes all three and publishes; the
    # stale retry text is cleared at ready.
    del store.raise_on["put"]
    assert await poll_once(db_session_factory, worker, t0 + RETRY_BACKOFF[0]) is Poll.PROCESSED
    r, derivatives, _ = await _ready_state(db_session_factory, row.id)
    # One failed attempt plus the one that succeeded (CK-37): attempt 2 in
    # the log, 2 on the row; the retry's deferral does not outlive `ready`.
    assert (r.status, r.attempts, r.last_error) == (MediaStatus.READY, 2, None)
    assert r.available_at is None
    assert len(derivatives) == 3 and len(store.published) == 3


async def test_a_rejected_credential_on_the_write_releases_the_row_unpenalized_and_says_why(
    db_session_factory, worker, monkeypatch
):
    # CK-57: `last_error` read None here until this phase — the release
    # settled status and claimed_at alone. Now it says why the row waits;
    # the count and the deferral are still exactly where they were.
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    store.raise_on["put"] = _client_error("AccessDenied", 403)
    assert await poll_once(db_session_factory, worker, t0) is Poll.BACKOFF
    r, derivatives, _ = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at, r.available_at, r.last_error) == (
        MediaStatus.UPLOADED, 0, None, t0, ERROR_CREDENTIAL_REJECTED,
    )
    assert derivatives == [] and quarantine_key(row.id) in store.quarantine


async def test_a_claim_lost_to_a_reclaim_writes_nothing_on_the_ready_transaction(
    db_session_factory, worker, monkeypatch
):
    # This worker stalled past RECLAIM_AFTER with the objects already
    # written; another reclaimed the row. The guarded update goes first,
    # so no derivative row and no total_bytes move — the other worker's
    # publish will overwrite the same three keys.
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    async with db_session_factory() as db:
        mine = await claim_next(db, t0)
        await db.commit()
    theirs = t0 + RECLAIM_AFTER + timedelta(minutes=1)
    async with db_session_factory() as db:
        other = await claim_next(db, theirs)
        await db.commit()
    assert other.id == row.id
    async with db_session_factory() as db:
        assert await handle_claimed(db, worker, mine, theirs + timedelta(minutes=1)) is Outcome.LOST_CLAIM
        await db.commit()
    r, derivatives, gathering = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.claimed_at, r.attempts) == (MediaStatus.PROCESSING, theirs, 1)
    assert derivatives == [] and gathering.total_bytes == 0
    assert "delete" not in store.stages()  # the original is the other worker's to delete


async def test_a_row_dead_lettered_at_reclaim_has_its_original_deleted(db_session_factory, worker, monkeypatch):
    t0 = _now()
    stale = t0 - RECLAIM_AFTER - timedelta(minutes=1)
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        row = _media(gathering.id, status=MediaStatus.PROCESSING, claimed_at=stale, attempts=MAX_ATTEMPTS - 1)
        db.add(row)
        await db.commit()
        media_id = row.id
    store = FakeStore(monkeypatch, {quarantine_key(media_id): GPS_PHOTO})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, _, _ = await _ready_state(db_session_factory, media_id)
    assert (r.status, r.attempts, r.last_error) == (MediaStatus.FAILED, MAX_ATTEMPTS, ERROR_ABANDONED)
    assert store.stages() == ["delete", "delete_backup"] and store.quarantine == {}


async def test_a_transient_error_climbs_the_ladder_and_dead_letters_on_the_third(
    db_session_factory, worker, monkeypatch
):
    _stub_head(monkeypatch, raises=_client_error("InternalError", 500))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)

    async def state():
        r = await _row(db_session_factory, row.id)
        return r.status, r.attempts, r.available_at, r.claimed_at, r.last_error

    # Attempt 1 fails: back to uploaded, one minute down the ladder.
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    status, attempts, available_at, claimed_at, last_error = await state()
    assert (status, attempts, claimed_at) == (MediaStatus.UPLOADED, 1, None)
    assert available_at == t0 + RETRY_BACKOFF[0]
    assert "attempt 1 of 3" in last_error and "ClientError" in last_error and "InternalError" in last_error

    # Not claimable until then.
    assert await poll_once(db_session_factory, worker, t0 + timedelta(seconds=30)) is Poll.IDLE

    # Attempt 2 fails: five minutes.
    t1 = t0 + RETRY_BACKOFF[0]
    assert await poll_once(db_session_factory, worker, t1) is Poll.PROCESSED
    status, attempts, available_at, claimed_at, _ = await state()
    assert (status, attempts, claimed_at) == (MediaStatus.UPLOADED, 2, None)
    assert available_at == t1 + RETRY_BACKOFF[1]

    # Attempt 3 fails: dead-letter.
    t2 = t1 + RETRY_BACKOFF[1]
    assert await poll_once(db_session_factory, worker, t2) is Poll.PROCESSED
    status, attempts, _, claimed_at, last_error = await state()
    assert (status, attempts, claimed_at) == (MediaStatus.FAILED, MAX_ATTEMPTS, None)
    assert "after 3 attempts" in last_error
    for never in (WORKER_KEY_ID, "X-Amz", "uploads/"):
        assert never not in last_error
    assert await poll_once(db_session_factory, worker, t2 + timedelta(hours=1)) is Poll.IDLE


async def test_a_network_error_is_transient_too(db_session_factory, worker, monkeypatch):
    _stub_head(monkeypatch, raises=EndpointConnectionError(endpoint_url="https://r2.invalid"))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.available_at) == (MediaStatus.UPLOADED, 1, t0 + RETRY_BACKOFF[0])
    assert "EndpointConnectionError" in r.last_error
    assert "r2.invalid" not in r.last_error  # the endpoint is configuration, not the outcome


async def test_a_rejected_credential_releases_the_row_unpenalized_says_why_and_backs_off(
    db_session_factory, worker, monkeypatch
):
    # The third class: the store rejected the WORKER, not the row. A
    # mistyped dashboard value must not dead-letter every photograph in the
    # queue within minutes — the row is released with nothing counted
    # against it, saying why (CK-57), and the loop backs off instead of
    # draining.
    _stub_head(monkeypatch, raises=_client_error("AccessDenied", 403))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    assert await poll_once(db_session_factory, worker, t0) is Poll.BACKOFF
    r = await _row(db_session_factory, row.id)
    assert r.status == MediaStatus.UPLOADED
    assert r.attempts == 0
    assert r.claimed_at is None
    assert r.available_at == t0  # unchanged: claimable the moment the credential is fixed
    # CK-57: the reason is written — the one column "untouched" never
    # covered. Until then this read None, and a row waiting on the worker
    # said nothing (or, after a transient failure, something stale).
    assert r.last_error == ERROR_CREDENTIAL_REJECTED
    for never in (WORKER_KEY_ID, "X-Amz", "uploads/", "AccessDenied"):
        assert never not in r.last_error


def test_the_credential_test_knows_botocores_two_shapes_and_keeps_400_out():
    """(gv) measured, against one rejected credential in one process:
    head_object -> '401', get_object -> 'Unauthorized'. botocore's own
    parser reproduces that here — a bodiless response carries the bare
    status, an XML body the named code — and the SHAPE is asserted before
    the classification: if botocore ever changed it, that is a finding to
    report, never a reason to move these assertions."""
    head_401 = _botocore_error(401)
    get_401 = _botocore_error(401, body=_xml_error("Unauthorized"), operation="GetObject")
    assert ingest._error_code(head_401) == "401"  # the HEAD's shape: the bare status
    assert ingest._error_code(get_401) == "Unauthorized"  # the GET's shape: the named code
    assert head_401.response["ResponseMetadata"]["HTTPStatusCode"] == 401
    # The set stays named-only; the numeric knowledge is the helper's alone.
    assert not any(code.isdigit() for code in ingest.CREDENTIAL_REJECTED_CODES)
    assert "Unauthorized" in ingest.CREDENTIAL_REJECTED_CODES  # what R2 named on the GET
    # Both shapes, one answer — and 403 the same way.
    assert ingest._is_credential_rejected(head_401)
    assert ingest._is_credential_rejected(get_401)
    assert ingest._is_credential_rejected(_botocore_error(403))
    assert ingest._is_credential_rejected(
        _botocore_error(403, body=_xml_error("AccessDenied"), operation="PutObject")
    )
    # 400 STAYS OUT, in either shape: a malformed request is not a
    # credential fact — a wrong-LENGTH key id draws InvalidArgument / 400
    # ((gv)'s first run), and config.py refuses that id at boot instead.
    assert not ingest._is_credential_rejected(_botocore_error(400))
    assert not ingest._is_credential_rejected(_botocore_error(400, body=_xml_error("InvalidArgument")))
    # Nothing else moved: absence and a silent store classify as they did.
    assert not ingest._is_credential_rejected(_botocore_error(404))
    assert not ingest._is_credential_rejected(
        _botocore_error(404, body=_xml_error("NoSuchKey"), operation="GetObject")
    )
    assert not ingest._is_credential_rejected(_botocore_error(500))
    assert not ingest._is_credential_rejected(_botocore_error(500, body=_xml_error("InternalError")))
    assert not ingest._is_credential_rejected(_botocore_error(503, body=_xml_error("SlowDown")))
    # A ClientError carrying neither a named code nor a status is not a rejection.
    assert not ingest._is_credential_rejected(ClientError({"Error": {"Code": "Whatever"}}, "HeadObject"))


@pytest.mark.parametrize(
    "status, body, shape",
    [
        (401, b"", "the HEAD's shape: Error.Code '401', no named code"),
        (403, b"", "the HEAD's shape: Error.Code '403', no named code"),
        (401, _xml_error("Unauthorized"), "the GET's shape: the named code R2 answered (gv)"),
    ],
    ids=["head-401", "head-403", "get-unauthorized"],
)
async def test_a_rejected_credential_in_the_shape_the_read_path_delivers_releases_the_row(
    db_session_factory, worker, monkeypatch, status, body, shape
):
    """THE DEFECT CK-61 CLOSES. From CK-35 to CK-60 the test above stubbed a
    NAMED code, so the branch was green on an input the ingest read path
    can never deliver: its first store call is a HEAD, a HEAD has no XML
    body, and botocore reports the bare status. Proved on the deploy twice
    on 2026-09-25 — R2 answered 401, the release never fired, and the row
    climbed the transient ladder ("attempt 1 of 3: storage did not answer
    (read: ClientError (401))") toward the dead-letter the class exists to
    prevent. Now both shapes release, through one helper, one path."""
    _stub_head(monkeypatch, raises=_botocore_error(status, body=body))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    assert await poll_once(db_session_factory, worker, t0) is Poll.BACKOFF, shape
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at, r.available_at) == (
        MediaStatus.UPLOADED, 0, None, t0,
    ), shape
    assert r.last_error == ERROR_CREDENTIAL_REJECTED, shape
    # Not the transient rung (gv) read: no attempt counted, no deferral, and
    # neither the status nor the code in the reason.
    for never in ("attempt 1 of", str(status), "Unauthorized", "storage did not answer", WORKER_KEY_ID):
        assert never not in r.last_error


@pytest.mark.parametrize(
    "status, body, shape",
    [
        (400, b"", "a bodiless 400: Error.Code '400'"),
        (400, _xml_error("InvalidArgument"), "InvalidArgument: a wrong-LENGTH key id, (gv)'s first run"),
    ],
    ids=["bare-400", "invalid-argument"],
)
async def test_a_malformed_request_is_transient_and_is_never_released(
    db_session_factory, worker, monkeypatch, status, body, shape
):
    """THE PIN THAT KEEPS 400 OUT. R2 length-validates before it
    authenticates, so a wrong-length key id draws InvalidArgument / 400 — a
    malformed REQUEST, not a credential fact — and a classifier that read
    400 as the worker's configuration would release every genuinely bad
    request forever. Transient here, exactly as before CK-61; the
    wrong-length id is caught at BOOT by config.py instead (the config
    section's test)."""
    _stub_head(monkeypatch, raises=_botocore_error(status, body=body))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED, shape
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at, r.available_at) == (
        MediaStatus.UPLOADED, 1, None, t0 + RETRY_BACKOFF[0],
    ), shape
    assert r.last_error != ERROR_CREDENTIAL_REJECTED
    assert "attempt 1 of 3" in r.last_error and "ClientError" in r.last_error
    assert ("InvalidArgument" if body else "400") in r.last_error


async def test_a_rejected_credential_on_the_write_in_the_heads_shape_releases_the_row(
    db_session_factory, worker, monkeypatch
):
    """The write branch's FIRST coverage on the numeric shape (CK-61). (gv)
    could never reach it — the HEAD precedes the write, and the HEAD's own
    misclassification took the row off the path — so until now the branch
    was untested rather than working. A bodiless 401 on the PUT releases
    exactly as the named code does (the test above), and nothing was
    written or counted."""
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    store.raise_on["put"] = _botocore_error(401, operation="PutObject")
    assert await poll_once(db_session_factory, worker, t0) is Poll.BACKOFF
    r, derivatives, _ = await _ready_state(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at, r.available_at, r.last_error) == (
        MediaStatus.UPLOADED, 0, None, t0, ERROR_CREDENTIAL_REJECTED,
    )
    assert derivatives == [] and quarantine_key(row.id) in store.quarantine
    assert store.published == {}


async def test_a_release_replaces_a_stale_reason_and_the_next_success_clears_it(
    db_session_factory, worker, monkeypatch
):
    # THE DEFECT CK-57 CLOSES, on the ingest ladder. A transient failure
    # leaves the retry text; until CK-57 a release on a rejected credential
    # left that text standing, so a row waiting on the WORKER read as a row
    # waiting on the STORE — a stale reason with nothing to say it was
    # stale. Now the release writes its own reason over it, penalizing
    # nothing (attempts and available_at exactly as the transient failure
    # left them), and the success that follows clears it: last_error is
    # why the row is not progressing right now, and nothing older.
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})

    store.raise_on["head"] = _client_error("InternalError", 500)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, row.id)
    stale = r.last_error
    assert "attempt 1 of 3" in stale and r.attempts == 1
    assert r.available_at == t0 + RETRY_BACKOFF[0]

    store.raise_on["head"] = _client_error("SignatureDoesNotMatch", 403)
    t1 = t0 + RETRY_BACKOFF[0]
    assert await poll_once(db_session_factory, worker, t1) is Poll.BACKOFF
    r = await _row(db_session_factory, row.id)
    assert r.last_error == ERROR_CREDENTIAL_REJECTED
    assert r.last_error != stale
    # Unpenalized: the transient failure's count and deferral, untouched.
    assert (r.status, r.attempts, r.claimed_at, r.available_at) == (
        MediaStatus.UPLOADED, 1, None, t0 + RETRY_BACKOFF[0],
    )

    del store.raise_on["head"]
    assert await poll_once(db_session_factory, worker, t1) is Poll.PROCESSED
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.last_error) == (MediaStatus.READY, 2, None)


async def test_a_claim_lost_to_a_reclaim_cannot_overwrite_the_other_workers_outcome(
    db_session_factory, worker, monkeypatch
):
    # This worker stalled past RECLAIM_AFTER; another reclaimed the row. Its
    # late outcome is void: the guarded update writes nothing.
    _stub_head(monkeypatch, None)
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    async with db_session_factory() as db:
        mine = await claim_next(db, t0)
        await db.commit()
    assert mine.claimed_at == t0

    theirs = t0 + RECLAIM_AFTER + timedelta(minutes=1)
    async with db_session_factory() as db:
        other = await claim_next(db, theirs)  # the reclaim
        await db.commit()
    assert other.id == row.id and other.claimed_at == theirs and other.attempts == 1

    async with db_session_factory() as db:
        assert await handle_claimed(db, worker, mine, theirs + timedelta(minutes=1)) is Outcome.LOST_CLAIM
        await db.commit()
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.claimed_at, r.attempts, r.last_error) == (MediaStatus.PROCESSING, theirs, 1, None)


# --- the reservation (step 4) ---------------------------------------------------


async def test_dead_lettering_releases_the_quota_reservation(db_session_factory, worker, monkeypatch):
    # No second mechanism: `failed` is outside IN_FLIGHT_STATUSES, so the one
    # quota path stops counting the row the moment the worker marks it. In
    # photographs since CK-51b: two in flight, then one, then none — the
    # declared sizes (4096 and 2048) decide nothing.
    _stub_head(monkeypatch, None)
    async with db_session_factory() as db:
        keeper = await _mk_account(db)
        gathering = await _mk_gathering(db, host_account_id=keeper.id)
        await keeping.keep(db, keeper, gathering)
        db.add(_media(gathering.id, status=MediaStatus.UPLOADED, size=4096))
        db.add(_media(gathering.id, status=MediaStatus.UPLOADED, size=2048, created_at=_now() + timedelta(seconds=1)))
        await db.commit()
        keeper_id, gathering_id = keeper.id, gathering.id

    async with db_session_factory() as db:
        keeper = await db.get(Account, keeper_id)
        assert await keeping.account_usage(db, keeper) == 2

    assert await poll_once(db_session_factory, worker, _now()) is Poll.PROCESSED
    async with db_session_factory() as db:
        keeper = await db.get(Account, keeper_id)
        assert await keeping.account_usage(db, keeper) == 1  # one released
    assert await poll_once(db_session_factory, worker, _now()) is Poll.PROCESSED
    async with db_session_factory() as db:
        keeper = await db.get(Account, keeper_id)
        assert await keeping.account_usage(db, keeper) == 0
        gathering = await db.get(Gathering, gathering_id)
        assert (gathering.total_bytes, gathering.photo_count) == (0, 0)  # untouched, CK-36's / CK-51a's


# --- the loop --------------------------------------------------------------------


async def test_run_once_drains_the_queue_without_sleeping_then_exits(db_session_factory, worker, monkeypatch):
    _stub_head(monkeypatch, None)
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        db.add_all(
            [
                _media(gathering.id, status=MediaStatus.UPLOADED, created_at=_now() - timedelta(minutes=2)),
                _media(gathering.id, status=MediaStatus.UPLOADED, created_at=_now() - timedelta(minutes=1)),
            ]
        )
        await db.commit()
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    code = await run(db_session_factory, worker, stop=asyncio.Event(), once=True, sleep=fake_sleep)
    assert code == 0
    assert sleeps == []  # continuous drain while work remains
    async with db_session_factory() as db:
        statuses = (await db.execute(select(Media.status))).scalars().all()
        assert statuses == [MediaStatus.FAILED, MediaStatus.FAILED]


async def test_idle_polling_is_five_seconds_jittered(db_session_factory, worker):
    sleeps: list[float] = []
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        if len(sleeps) == 4:
            stop.set()

    assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep) == 0
    assert len(sleeps) == 4
    assert all(IDLE_POLL - IDLE_JITTER <= d <= IDLE_POLL + IDLE_JITTER for d in sleeps)
    # CK-62: and none of them in the backoff band — the idle interval is not
    # the misconfigured one, pinned from this side too.
    assert not any(_in_backoff_band(d) for d in sleeps), sleeps


async def test_the_worker_retries_rather_than_crash_looping_when_the_schema_is_not_ready(
    db_session_factory, worker, monkeypatch
):
    """Record §8: a push deploys both services, only the web service
    migrates, and the worker may start against a schema that is not there
    yet. Against a REAL missing column — renamed away for the duration —
    the poll reports not-ready, the loop keeps polling, and once the column
    is back the next poll succeeds. Nobody tests this until it bites on a
    deploy; this is the test."""
    _stub_head(monkeypatch, None)
    await _uploaded_row(db_session_factory)

    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE media RENAME COLUMN claimed_at TO claimed_at_not_yet"))
    try:
        assert await poll_once(db_session_factory, worker) is Poll.NOT_READY

        sleeps: list[float] = []
        stop = asyncio.Event()

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)
            if len(sleeps) == 3:
                stop.set()

        # Three failed polls, three sleeps, no exception, no exit.
        assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep) == 0
        assert len(sleeps) == 3
        # --once reports the condition rather than pretending the queue was empty.
        assert await run(db_session_factory, worker, stop=asyncio.Event(), once=True, sleep=fake_sleep) == 1
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("ALTER TABLE media RENAME COLUMN claimed_at_not_yet TO claimed_at"))

    # The migration landed: the same worker, untouched, gets on with it.
    assert await poll_once(db_session_factory, worker) is Poll.PROCESSED
    assert await poll_once(db_session_factory, worker) is Poll.IDLE


async def test_an_unexpected_exception_in_a_poll_does_not_kill_the_loop(db_session_factory, worker, monkeypatch):
    # Beyond the schema case: the loop boundary survives anything, logs it,
    # and keeps polling — a worker that dies takes every upload with it.
    async def boom(*args, **kwargs):
        raise RuntimeError("a bug")

    monkeypatch.setattr(ingest, "claim_next", boom)
    sleeps: list[float] = []
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        stop.set()

    assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep) == 0
    assert len(sleeps) == 1


# --- the backoff (CK-62) ----------------------------------------------------------
# Poll.BACKOFF was returned on a rejected credential from CK-35 and branched on
# nowhere: `run` fell through to the idle sleep, so a condition only a
# dashboard edit can clear was retried every ~5 s — check (gx) counted one
# release line per ≈5 s for 24 minutes, the row unpenalised throughout. These
# pin the interval each outcome sleeps by the value handed to the injected
# `sleep`, with the two bands asserted DISJOINT so the outcomes cannot be
# confused, and NOT_READY pinned AT the idle interval on purpose: the worker
# starts before the web service has migrated and must pick up promptly, so
# that path is not to be slowed (render.yaml's worker block; the module
# docstring's rule 2).


def _in_backoff_band(delay: float) -> bool:
    return MISCONFIGURED_BACKOFF - IDLE_JITTER <= delay <= MISCONFIGURED_BACKOFF + IDLE_JITTER


def _in_idle_band(delay: float) -> bool:
    return IDLE_POLL - IDLE_JITTER <= delay <= IDLE_POLL + IDLE_JITTER


def test_the_backoff_is_a_minute_and_its_band_cannot_meet_the_idle_band():
    assert MISCONFIGURED_BACKOFF == 60.0
    assert (IDLE_POLL, IDLE_JITTER) == (5.0, 1.0)  # untouched by CK-62
    # Disjoint with room to spare: the shortest backoff sleep is longer than the
    # longest idle one, so a delay handed to `sleep` names its outcome.
    assert MISCONFIGURED_BACKOFF - IDLE_JITTER > IDLE_POLL + IDLE_JITTER
    # Loop pacing, not the per-row ladder. RETRY_BACKOFF's first rung is ALSO a
    # minute — a coincidence of values, not a shared constant — so the pin is
    # on the SOURCE: the loop module's CODE never names the ladder (a comment
    # may, to say why it is not used), so a change to either number cannot
    # move the other.
    assert RETRY_BACKOFF[0] == timedelta(minutes=1)
    assert not hasattr(worker_module, "RETRY_BACKOFF")
    code = [
        line
        for line in Path(worker_module.__file__).read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    ]
    assert not any("RETRY_BACKOFF" in line for line in code)


async def test_a_rejected_credential_backs_the_loop_off_for_a_minute_not_the_idle_interval(
    db_session_factory, worker, monkeypatch, caplog
):
    """The (gx) shape, run through `run` rather than `poll_once`: one uploaded
    row, the store refusing the worker credential on every HEAD (a bodiless
    401 — the shape a HEAD delivers, CK-61). Every pass releases the row and
    the loop sleeps MISCONFIGURED_BACKOFF — inside its band and outside the
    idle band — and after every pass the row is exactly as (gx) found it:
    `uploaded`, attempts 0, claimed_at cleared, available_at unchanged, the
    reason written. The ERROR line is logged once per pass, deliberately (an
    actively broken condition should recur in the log — the INTERVAL is what
    CK-62 changed, never the frequency), says what the loop now does, and
    carries no key id and no S3 code."""
    _stub_head(monkeypatch, raises=_botocore_error(401))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    sleeps: list[float] = []
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        if len(sleeps) == 4:
            stop.set()

    caplog.set_level(logging.ERROR, logger="covey-keep.worker")
    assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep) == 0
    assert len(sleeps) == 4
    assert all(_in_backoff_band(d) for d in sleeps), sleeps
    assert not any(_in_idle_band(d) for d in sleeps), sleeps
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at, r.available_at, r.last_error) == (
        MediaStatus.UPLOADED, 0, None, t0, ERROR_CREDENTIAL_REJECTED,
    )
    lines = [
        rec.getMessage()
        for rec in caplog.records
        if rec.name == "covey-keep.worker" and rec.levelno == logging.ERROR
    ]
    assert len(lines) == 4  # one per pass: four polls, four releases, four lines
    for line in lines:
        assert f"polls again in about {int(MISCONFIGURED_BACKOFF)} s" in line
        assert "not the idle interval" in line
        for never in (WORKER_KEY_ID, "Unauthorized", "X-Amz", "uploads/"):
            assert never not in line


async def test_not_ready_keeps_the_idle_interval_and_is_never_backed_off(
    db_session_factory, worker, monkeypatch
):
    """STEP 2's pin, so it cannot be undone quietly: a poll that cannot reach
    the database or finds the schema unmigrated sleeps the IDLE interval —
    never MISCONFIGURED_BACKOFF. The worker is designed to start before the
    web service has finished migrating (render.yaml's worker block) and to
    pick up the moment the schema lands; slowing this path would make a
    documented behaviour worse. Driven through a real member of the not-ready
    class raised from the claim (the missing-relation shape), and then through
    the bug path — an unexpected exception the loop coerces to NOT_READY —
    which must pace the same way."""
    sleeps: list[float] = []
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        if len(sleeps) % 3 == 0:
            stop.set()

    async def not_there(*args, **kwargs):
        raise ProgrammingError("SELECT", {}, Exception("relation media does not exist"))

    monkeypatch.setattr(ingest, "claim_next", not_there)
    assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep) == 0
    assert len(sleeps) == 3

    async def boom(*args, **kwargs):
        raise RuntimeError("a bug")

    monkeypatch.setattr(ingest, "claim_next", boom)
    stop.clear()
    assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep) == 0
    assert len(sleeps) == 6
    assert all(_in_idle_band(d) for d in sleeps), sleeps
    assert not any(_in_backoff_band(d) for d in sleeps), sleeps


async def test_once_exits_1_on_a_rejected_credential_without_sleeping(db_session_factory, worker, monkeypatch):
    """`--once` is unchanged by the backoff (the shell-side check, and what
    (gx)'s operator runs): the first non-PROCESSED poll ends the run — 1 for
    BACKOFF exactly as for NOT_READY, 0 for IDLE — and nothing is slept on the
    way out; a one-shot must not wait a minute to say the credential is wrong.
    The row is released exactly as under the loop."""
    _stub_head(monkeypatch, raises=_client_error("AccessDenied", 403))
    t0 = _now()
    row = await _uploaded_row(db_session_factory, available_at=t0)
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    assert await run(db_session_factory, worker, stop=asyncio.Event(), once=True, sleep=fake_sleep) == 1
    assert sleeps == []
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.attempts, r.claimed_at, r.available_at) == (MediaStatus.UPLOADED, 0, None, t0)


async def test_no_derivative_row_and_no_total_bytes_move_on_any_failure_path(db_session_factory, worker, monkeypatch):
    # Only the ready transaction writes a derivative row or moves
    # total_bytes - or, since CK-51a, photo_count; every failure outcome
    # leaves all three alone.
    outcomes = [None, _client_error("InternalError", 500)]
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        for i in range(len(outcomes)):
            db.add(_media(gathering.id, status=MediaStatus.UPLOADED, created_at=_now() + timedelta(seconds=i)))
        await db.commit()
        gathering_id = gathering.id
    for outcome in outcomes:
        if isinstance(outcome, Exception):
            _stub_head(monkeypatch, raises=outcome)
        else:
            _stub_head(monkeypatch, outcome)
        assert await poll_once(db_session_factory, worker, _now()) is Poll.PROCESSED
    async with db_session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(MediaDerivative)) == 0
        gathering = await db.get(Gathering, gathering_id)
        assert (gathering.total_bytes, gathering.photo_count) == (0, 0)
        states = set((await db.execute(select(Media.publication_state))).scalars().all())
        assert states == {PublicationState.PENDING}
        # And every row left `processing` behind: claimed_at is NULL on all.
        assert (await db.execute(select(func.count()).select_from(Media).where(Media.claimed_at.is_not(None)))).scalar_one() == 0


# --- CK-37 riders: the ready line, the attempt count, terminal rows ------------


async def test_the_ready_line_carries_the_rows_attempt_count_and_the_claim_to_ready_time(
    db_session_factory, worker, monkeypatch, caplog
):
    """Record §6.3's p95 target is stated on claim-to-ready, and until CK-37
    nothing the worker emitted could measure it (claimed_at is cleared at
    the outcome; CK-36's 4.712 s came from sampling the row). The `ready`
    line now carries the elapsed milliseconds — and the attempt number it
    prints is the row's own, persisted by the ready transaction, so the two
    surfaces can no longer disagree."""
    t0 = _now()
    row = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    match = re.search(
        rf"media {row.id}: ready — three layers written \(attempt (\d+), (\d+) ms claim-to-ready\)",
        caplog.text,
    )
    assert match, caplog.text
    attempt, elapsed_ms = int(match.group(1)), int(match.group(2))
    assert attempt == (await _row(db_session_factory, row.id)).attempts == 1
    # A real decode of a real photograph took a real, bounded time.
    assert 0 <= elapsed_ms < 60_000

    # After one abandoned claim the row says 2 — and so does the line.
    caplog.clear()
    stale = t0 - RECLAIM_AFTER - timedelta(minutes=1)
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        again = _media(gathering.id, status=MediaStatus.PROCESSING, size=len(GPS_PHOTO), claimed_at=stale)
        db.add(again)
        await db.commit()
        again_id = again.id
    FakeStore(monkeypatch, {quarantine_key(again_id): GPS_PHOTO})
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert f"media {again_id}: ready — three layers written (attempt 2, " in caplog.text
    assert (await _row(db_session_factory, again_id)).attempts == 2


async def test_terminal_rows_carry_no_deferral(db_session_factory, worker, monkeypatch):
    """`ready` and `failed` are never claimed again, so neither keeps an
    `available_at` (CK-37). CK-36's two deployed dead-letters kept the hour
    the CK-35 release had set — harmless while the claim predicate reads
    only `uploaded`/`processing`, and exactly the stale state a later
    predicate change would trip over. All four terminal paths: ready, the
    permanent failure, the third transient failure, the third abandonment."""
    t0 = _now()

    # ready — the deferral confirm stamped is cleared with the claim stamp.
    ready = await _uploaded_row(db_session_factory, size=len(GPS_PHOTO), available_at=t0)
    FakeStore(monkeypatch, {quarantine_key(ready.id): GPS_PHOTO})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, ready.id)
    assert (r.status, r.available_at, r.claimed_at) == (MediaStatus.READY, None, None)

    # permanent — the object is missing.
    missing = await _uploaded_row(db_session_factory, available_at=t0)
    _stub_head(monkeypatch, None)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, missing.id)
    assert (r.status, r.available_at, r.claimed_at) == (MediaStatus.FAILED, None, None)

    # transient, three times — the ladder sets a deferral twice, and the
    # dead-letter on the third clears it.
    flaky = await _uploaded_row(db_session_factory, available_at=t0)
    _stub_head(monkeypatch, raises=_client_error("InternalError", 500))
    t = t0
    for _ in range(MAX_ATTEMPTS):
        assert await poll_once(db_session_factory, worker, t) is Poll.PROCESSED
        r = await _row(db_session_factory, flaky.id)
        t = r.available_at or t
    assert (r.status, r.attempts, r.available_at, r.claimed_at) == (
        MediaStatus.FAILED,
        MAX_ATTEMPTS,
        None,
        None,
    )

    # abandoned three times — dead-lettered at reclaim.
    stale = t0 - RECLAIM_AFTER - timedelta(minutes=1)
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)
        abandoned = _media(
            gathering.id,
            status=MediaStatus.PROCESSING,
            claimed_at=stale,
            attempts=MAX_ATTEMPTS - 1,
            available_at=t0,
        )
        db.add(abandoned)
        await db.commit()
        abandoned_id = abandoned.id
    FakeStore(monkeypatch)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, abandoned_id)
    assert (r.status, r.available_at, r.claimed_at, r.last_error) == (
        MediaStatus.FAILED,
        None,
        None,
        ERROR_ABANDONED,
    )


# --- CK-41: the publication gate, applied in the publish transaction ----------


async def _gathering_row(
    db_session_factory, *, now: datetime, host_kind: AccountKind | None, requires_approval: bool | None = None
):
    """One claimable row on a gathering with a stated host (or none) and a
    stated own setting (or none) — the facts the ladder reads."""
    async with db_session_factory() as db:
        host_id = None
        if host_kind is not None:
            host = Account(kind=host_kind)
            db.add(host)
            await db.flush()
            host_id = host.id
        gathering = await _mk_gathering(db, host_account_id=host_id)
        gathering.requires_approval = requires_approval
        row = _media(gathering.id, status=MediaStatus.UPLOADED, size=len(GPS_PHOTO), available_at=now)
        db.add(row)
        await db.commit()
        return row, gathering.id


async def test_the_gate_is_applied_at_publish_open_goes_live_gated_stays_pending(
    db_session_factory, worker, monkeypatch
):
    """CK-36's publish suite, with the gate (CK-41): a person-hosted,
    groupless, privately joined gathering resolves OPEN, so its photograph
    is `ready` AND `live` after the one commit — the first time any media
    row reaches `live`; a gathering whose host said `true` (rung 1 — written
    directly, no endpoint writes it until CK-44) resolves GATED, so its
    photograph is `ready` and still `pending` for the host. Both read back
    from the database, and everything else about `ready` — three rows,
    bytes moved, no job state — identical between them."""
    t0 = _now()
    open_row, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    gated_row, _ = await _gathering_row(
        db_session_factory, now=t0, host_kind=AccountKind.PERSON, requires_approval=True
    )
    FakeStore(
        monkeypatch,
        {quarantine_key(open_row.id): GPS_PHOTO, quarantine_key(gated_row.id): GPS_PHOTO},
    )
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED

    for media_id, expected in ((open_row.id, PublicationState.LIVE), (gated_row.id, PublicationState.PENDING)):
        row, derivatives, gathering = await _ready_state(db_session_factory, media_id)
        assert row.status == MediaStatus.READY
        assert row.publication_state == expected
        assert len(derivatives) == 3
        assert gathering.total_bytes == sum(d.size_bytes for d in derivatives) > 0
        assert (row.claimed_at, row.available_at, row.last_error, row.attempts) == (None, None, None, 1)


async def test_an_organization_host_gates_at_publish_through_the_backstop(
    db_session_factory, worker, monkeypatch
):
    # No org account can be created through any endpoint yet; the host is
    # constructed directly so the backstop's wiring in the worker has a
    # subject before the church layer brings a real one.
    t0 = _now()
    row, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.ORGANIZATION)
    FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.PENDING)

    # And the host's own `false` beats the backstop (record §5: the admin
    # owns the switch).
    row, _ = await _gathering_row(
        db_session_factory, now=t0, host_kind=AccountKind.ORGANIZATION, requires_approval=False
    )
    FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.LIVE)


async def test_a_failed_row_stays_pending_even_where_the_gathering_resolves_open(
    db_session_factory, worker, monkeypatch
):
    # Dead-lettering is not publishing: the gate is applied by the ready
    # transaction alone, and no dead-letter path touches publication_state.
    t0 = _now()
    missing, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    _stub_head(monkeypatch, None)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, missing.id)
    assert (r.status, r.publication_state) == (MediaStatus.FAILED, PublicationState.PENDING)

    undecodable, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    FakeStore(monkeypatch, {quarantine_key(undecodable.id): b"not a photograph at all"})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, undecodable.id)
    assert (r.status, r.publication_state) == (MediaStatus.FAILED, PublicationState.PENDING)


async def test_the_gate_is_resolved_at_publish_time_not_snapshotted_at_confirm(
    db_session_factory, worker, monkeypatch
):
    """A host who turns review on between the upload and its processing gets
    a photograph that waits (CK-41): the row was confirmed into an OPEN
    gathering, the setting flips to `true` before the claim, and the publish
    transaction reads the gathering then — `ready`, still `pending`. And the
    reverse: confirmed into a gated gathering, flipped open before the
    claim, published `live`. Nothing on the media row could have said
    otherwise, because nothing about the gate is stored there."""
    t0 = _now()
    waits, waits_gathering = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    goes, goes_gathering = await _gathering_row(
        db_session_factory, now=t0, host_kind=AccountKind.PERSON, requires_approval=True
    )
    async with db_session_factory() as db:
        (await db.get(Gathering, waits_gathering)).requires_approval = True
        (await db.get(Gathering, goes_gathering)).requires_approval = None
        await db.commit()
    FakeStore(monkeypatch, {quarantine_key(waits.id): GPS_PHOTO, quarantine_key(goes.id): GPS_PHOTO})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, waits.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.PENDING)
    r = await _row(db_session_factory, goes.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.LIVE)


async def test_live_lands_in_the_ready_transaction_never_beside_it(
    db_session_factory, worker, monkeypatch, caplog
):
    """At the instant of the delete — after the one commit — a second
    session already sees `ready`, three rows, the bytes moved AND `live`
    together: a photograph that is ready but not published, or published
    but not counted, is a state nothing here can produce. And the worker
    says so on its own line, after the `ready` line."""
    t0 = _now()
    row, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    store = FakeStore(monkeypatch, {quarantine_key(row.id): GPS_PHOTO})
    seen: list[tuple] = []

    async def observe(key):
        r, derivatives, gathering = await _ready_state(db_session_factory, row.id)
        seen.append((r.status, r.publication_state, len(derivatives), gathering.total_bytes))

    store.on_delete = observe
    with caplog.at_level(logging.INFO, logger="covey-keep.worker"):
        assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert seen == [(MediaStatus.READY, PublicationState.LIVE, 3, seen[0][3])]
    assert seen[0][3] > 0
    ready_line = caplog.text.index(f"media {row.id}: ready — three layers written")
    live_line = caplog.text.index(f"media {row.id}: live — the gathering resolves open")
    assert ready_line < live_line


# --- CK-43: the publication stamp, and the `removed` guard pinned ---------------


async def test_the_worker_stamps_published_at_and_leaves_the_publisher_null(
    db_session_factory, worker, monkeypatch
):
    """The publication stamp (0020; the-hosts-review record §7) from the
    worker's side: where the gathering resolves OPEN the ready transaction
    writes `published_at` in the same statement as `live` and leaves
    `published_by_person_id` NULL — NULL IS THE FACT that the rule
    published it and no person did. Where it resolves GATED neither is
    written (the host's publish will write both). A `failed` row carries
    neither on either permanent path."""
    t0 = _now()
    open_row, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    gated_row, _ = await _gathering_row(
        db_session_factory, now=t0, host_kind=AccountKind.PERSON, requires_approval=True
    )
    FakeStore(
        monkeypatch,
        {quarantine_key(open_row.id): GPS_PHOTO, quarantine_key(gated_row.id): GPS_PHOTO},
    )
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED

    r = await _row(db_session_factory, open_row.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.LIVE)
    assert r.published_at is not None
    assert r.published_by_person_id is None
    r = await _row(db_session_factory, gated_row.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.PENDING)
    assert (r.published_at, r.published_by_person_id) == (None, None)

    missing, _ = await _gathering_row(db_session_factory, now=t0, host_kind=AccountKind.PERSON)
    _stub_head(monkeypatch, None)
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r = await _row(db_session_factory, missing.id)
    assert (r.status, r.published_at, r.published_by_person_id) == (MediaStatus.FAILED, None, None)


async def test_a_removed_row_reclaimed_stays_removed_and_unstamped(db_session_factory, worker, monkeypatch):
    """The `removed` guard, pinned against a constructed subject (the
    finding CK-42.1 recorded: the `CASE` that writes `live` — and now
    `published_at` — only over `pending` had no committed test). A stalled
    `processing` row that is already `removed` is re-claimed, processed to
    `ready`, and stays `removed` with no stamp: a takedown is never undone
    by the worker, and never re-dated. No product path produces this
    sequence today (decline requires `ready`, and a `ready` row is never
    claimed again); the guard holds against a future one anyway."""
    t0 = _now()
    stale = t0 - RECLAIM_AFTER - timedelta(minutes=1)
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db)  # hostless: resolves open — the guard is the only thing in the way
        row = _media(gathering.id, status=MediaStatus.PROCESSING, size=len(GPS_PHOTO), claimed_at=stale)
        row.publication_state = PublicationState.REMOVED
        row.removed_at = t0 - timedelta(hours=1)
        db.add(row)
        await db.commit()
        media_id = row.id
    FakeStore(monkeypatch, {quarantine_key(media_id): GPS_PHOTO})
    assert await poll_once(db_session_factory, worker, t0) is Poll.PROCESSED
    r, derivatives, gathering = await _ready_state(db_session_factory, media_id)
    assert r.status == MediaStatus.READY and len(derivatives) == 3
    assert r.publication_state == PublicationState.REMOVED
    assert (r.published_at, r.published_by_person_id) == (None, None)
    assert r.removed_at is not None
    # It is `ready`, it holds its layers and its bytes, and it COUNTS: the
    # criterion for both columns is the rung, never the publication state
    # (CK-51a, 0024 - the verifier's invariant is stated the same way).
    assert gathering.total_bytes == sum(d.size_bytes for d in derivatives) > 0
    assert gathering.photo_count == 1


# --- the sweep (CK-59) --------------------------------------------------------
# The loop's half of the bin sweep: OFF unless WorkerSettings.sweep_enabled
# (and `run`'s own default), run only from an IDLE poll and only once per
# SWEEP_INTERVAL, its marks drained before the loop sleeps, one INFO line
# naming a count and nothing else. The function's half — the window, the
# limit, the guard, the memorial — is in test_destruction.py. Nothing here
# asserts on a filename or a caption.

# The shape the sweep's SELECT has at the cursor (asyncpg renders the bound
# cutoff as a positional parameter after this). The flag-on test asserts it
# IS emitted, which is what makes the flag-off test's "never emitted" mean
# something.
_SWEEP_PREDICATE = "removed_at <="


class _Clock:
    """A monotonic clock the test advances by hand (`run`'s `clock`)."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


async def _expired_removed_row(db_session_factory, store: FakeStore | None = None) -> Media:
    """A `ready` + `removed` photograph 31 days into its bin — exactly what
    the sweep exists to take — with three derivative rows, and the objects
    in the published bucket where a store is given, so a destruction has
    something to delete. The gathering's counters agree with the row."""
    async with db_session_factory() as db:
        gathering = await _mk_gathering(db, photo_count=1, total_bytes=3 * 1000)
        row = _media(gathering.id, status=MediaStatus.READY)
        row.publication_state = PublicationState.REMOVED
        row.removed_at = _now() - timedelta(days=31)
        db.add(row)
        await db.flush()
        for layer in MediaLayer:
            key = published_key(row.id, layer)
            db.add(
                MediaDerivative(
                    media_id=row.id,
                    layer=layer,
                    storage_key=key,
                    content_type="image/webp",
                    size_bytes=1000,
                    storage_class=STORAGE_CLASS_STANDARD,
                )
            )
            if store is not None:
                store.published[key] = (b"x", "image/webp", STORAGE_CLASS_STANDARD)
        await db.commit()
        return row


def _observe(monkeypatch, events: list) -> None:
    """Record every poll outcome and every sweep pass, in order, through the
    names `run` reaches them by."""
    real_poll = worker_module.poll_once
    real_sweep = destruction.sweep_expired_bin

    async def poll(*args, **kwargs):
        outcome = await real_poll(*args, **kwargs)
        events.append(("poll", outcome))
        return outcome

    async def sweep(db, now, *, limit):
        marked = await real_sweep(db, now, limit=limit)
        events.append(("sweep", marked, limit))
        return marked

    monkeypatch.setattr(worker_module, "poll_once", poll)
    monkeypatch.setattr(destruction, "sweep_expired_bin", sweep)


def test_the_sweeps_numbers_and_that_its_switch_reads_a_dashboard_string(monkeypatch):
    assert SWEEP_INTERVAL == 15 * 60.0
    assert SWEEP_BATCH == 20
    # The six alone: the switch is off. That is what the deployed worker
    # boots with until someone sets the seventh in its dashboard.
    for name in WORKER_ENV:
        monkeypatch.setenv(name, WORKER_ENV[name])
    monkeypatch.delenv("SWEEP_ENABLED", raising=False)
    assert WorkerSettings(_env_file=None).sweep_enabled is False
    # And the string a dashboard (or render.yaml) holds parses as a boolean,
    # both ways — the slot was declared `"false"` from CK-59 and reads
    # `"true"` since CK-73.2 (the sweep switched on at (gt), 2026-10-19);
    # the CODE default, asserted above, stays off either way.
    monkeypatch.setenv("SWEEP_ENABLED", "false")
    assert WorkerSettings(_env_file=None).sweep_enabled is False
    monkeypatch.setenv("SWEEP_ENABLED", "true")
    assert WorkerSettings(_env_file=None).sweep_enabled is True


async def test_the_sweep_is_off_by_default_and_runs_no_query(db_session_factory, worker, monkeypatch):
    """THE FLAG-OFF PROOF (the kickoff's test plan, item 4): shipping dark
    is a claim, so it is proven rather than assumed. With `sweep_enabled`
    left at its default — what a worker booted with the six variables runs
    with — the loop is driven past four whole SWEEP_INTERVALs against a row
    that is exactly what the sweep exists to take, and nothing is marked
    and no sweep query runs: not through the function (stubbed to fail
    loudly if reached) and not at the cursor (no statement carries the
    sweep's predicate — the shape the flag-on test shows the sweep does
    emit)."""
    row = await _expired_removed_row(db_session_factory)

    async def never(*args, **kwargs):
        raise AssertionError("the sweep ran with the flag off")

    monkeypatch.setattr(destruction, "sweep_expired_bin", never)
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    clock = _Clock()
    sleeps: list[float] = []
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        clock.t += SWEEP_INTERVAL  # every idle sleep crosses a whole interval
        if len(sleeps) == 4:
            stop.set()

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep, clock=clock) == 0
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)
    assert len(sleeps) == 4
    assert statements, "the loop polled"
    assert not [s for s in statements if _SWEEP_PREDICATE in s]
    r = await _row(db_session_factory, row.id)
    assert (r.status, r.publication_state) == (MediaStatus.READY, PublicationState.REMOVED)
    async with db_session_factory() as db:
        gathering = await db.get(Gathering, row.gathering_id)
        assert (gathering.photo_count, gathering.total_bytes) == (1, 3000)


async def test_with_the_flag_on_the_sweep_runs_from_idle_on_the_interval_and_drains_its_marks(
    db_session_factory, worker, monkeypatch, caplog
):
    """Flag on: the first idle poll after boot sweeps (an operator who turns
    the switch on sees the line at once), the mark is claimed and DESTROYED
    — the three published objects gone — before the loop sleeps, the next
    pass waits a whole SWEEP_INTERVAL and not one idle poll less, and a
    pass that marks nothing logs nothing. The one INFO line carries the
    count and nothing else."""
    store = FakeStore(monkeypatch)
    row = await _expired_removed_row(db_session_factory, store)
    assert len(store.published) == 3
    events: list = []
    _observe(monkeypatch, events)
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    clock = _Clock()
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        events.append(("sleep",))
        clock.t += 60.0  # a minute per idle sleep: the interval elapses at the fifteenth
        if len([e for e in events if e == ("sleep",)]) == 16:
            stop.set()

    caplog.set_level(logging.INFO, logger="covey-keep.worker")
    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        assert (
            await run(db_session_factory, worker, stop=stop, sleep=fake_sleep, sweep_enabled=True, clock=clock)
            == 0
        )
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)

    # Boot: idle, sweep (one mark), the mark drained — claimed and destroyed
    # — then idle again, and only then the first sleep.
    assert events[:5] == [
        ("poll", Poll.IDLE),
        ("sweep", 1, SWEEP_BATCH),
        ("poll", Poll.PROCESSED),
        ("poll", Poll.IDLE),
        ("sleep",),
    ]
    # Fourteen idle cycles with no pass: the interval has not elapsed.
    assert events[5:33] == [("poll", Poll.IDLE), ("sleep",)] * 14
    # The fifteenth minute: one more pass, marking nothing, then a sleep — not a
    # poll, because there was nothing to drain.
    assert events[33:] == [("poll", Poll.IDLE), ("sweep", 0, SWEEP_BATCH), ("sleep",)]
    assert [s for s in statements if _SWEEP_PREDICATE in s], "the sweep's predicate reached the cursor"

    r = await _row(db_session_factory, row.id)
    assert r.status is MediaStatus.DESTROYED
    assert r.publication_state is PublicationState.REMOVED  # untouched: destruction is not a publication decision
    assert store.published == {}
    async with db_session_factory() as db:
        assert (await db.scalar(select(func.count()).where(MediaDerivative.media_id == row.id))) == 0
        gathering = await db.get(Gathering, row.gathering_id)
        assert (gathering.photo_count, gathering.total_bytes) == (0, 0)

    sweep_lines = [
        rec.getMessage()
        for rec in caplog.records
        if rec.name == "covey-keep.worker" and "bin sweep" in rec.getMessage()
    ]
    assert sweep_lines == [
        "bin sweep: 1 photograph(s) marked for destruction; their retrieval window has closed"
    ]
    assert str(row.id) not in sweep_lines[0]


async def test_the_queue_drains_before_the_sweep_and_once_drains_the_marks_too(
    db_session_factory, worker, monkeypatch
):
    """Never between drains: two uploads ahead of an expired removed row,
    `--once` with the switch on. The queue drains first, THEN the idle poll
    sweeps, THEN the mark is drained, and the loop exits 0 at the next idle
    without sleeping — the operator's sweep from a shell, and the proof
    that a pass is never interleaved between two PROCESSED polls."""
    store = FakeStore(monkeypatch)  # an empty quarantine: both uploads dead-letter on their HEAD
    row = await _expired_removed_row(db_session_factory, store)
    first = await _uploaded_row(db_session_factory, created_at=_now() - timedelta(minutes=2))
    second = await _uploaded_row(db_session_factory, created_at=_now() - timedelta(minutes=1))
    events: list = []
    _observe(monkeypatch, events)
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    assert (
        await run(
            db_session_factory,
            worker,
            stop=asyncio.Event(),
            once=True,
            sleep=fake_sleep,
            sweep_enabled=True,
            clock=_Clock(),
        )
        == 0
    )
    assert events == [
        ("poll", Poll.PROCESSED),
        ("poll", Poll.PROCESSED),
        ("poll", Poll.IDLE),
        ("sweep", 1, SWEEP_BATCH),
        ("poll", Poll.PROCESSED),
        ("poll", Poll.IDLE),
    ]
    assert sleeps == []
    assert (await _row(db_session_factory, first.id)).status is MediaStatus.FAILED
    assert (await _row(db_session_factory, second.id)).status is MediaStatus.FAILED
    assert (await _row(db_session_factory, row.id)).status is MediaStatus.DESTROYED
    assert store.published == {}


async def test_a_failing_sweep_is_logged_and_the_worker_keeps_polling(
    db_session_factory, worker, monkeypatch, caplog
):
    # The poll's own rule, applied to the pass: a schema not there yet is a
    # warning and a retry at the NEXT interval (never a hot loop on the
    # next idle poll); a bug in the pass is logged with its traceback; and
    # neither ends the worker, because a worker that dies takes every
    # upload with it.
    calls: list[int] = []

    async def failing(db, now, *, limit):
        calls.append(len(calls))
        if len(calls) == 1:
            raise ProgrammingError("SELECT", {}, Exception("relation media does not exist"))
        raise RuntimeError("a bug in the pass")

    monkeypatch.setattr(destruction, "sweep_expired_bin", failing)
    clock = _Clock()
    sleeps: list[float] = []
    stop = asyncio.Event()

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        clock.t += SWEEP_INTERVAL
        if len(sleeps) == 3:
            stop.set()

    caplog.set_level(logging.WARNING, logger="covey-keep.worker")
    assert await run(db_session_factory, worker, stop=stop, sleep=fake_sleep, sweep_enabled=True, clock=clock) == 0
    assert len(calls) == 3 and len(sleeps) == 3  # one pass per interval, each followed by a sleep
    messages = [rec.getMessage() for rec in caplog.records if rec.name == "covey-keep.worker"]
    assert any("bin sweep failed (ProgrammingError)" in m for m in messages)
    assert any("bin sweep raised unexpectedly" in m for m in messages)

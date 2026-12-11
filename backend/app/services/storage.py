"""Storage — the one home for R2 access (CK-33).

Two buckets, two credentials, and the point of this module is that they are
never interchangeable (media pipeline record §3, §8, §11):

- The UPLOAD credential (`R2_UPLOAD_*`) is scoped to the quarantine bucket
  only, Object Read & Write. It signs the presigned PUT a browser uploads
  through, and it can read, confirm (HEAD) and delete what landed there. R2
  has no write-only level, so "can read quarantine" is the honest bound of
  the split (§3 at 1.3.0) — pinned POSITIVELY by
  scripts/verify_r2_credentials.py so a later scope change is visible.
- The SERVE credential (`R2_SERVE_*`) is scoped to the published bucket
  only, Object Read only. It signs the presigned GET a reader fetches a
  published derivative through. IT CANNOT READ QUARANTINE — which is what
  makes "nothing is ever served from quarantine" a property of the
  credential rather than a rule every handler must remember. The verifier
  script proves that against live R2; until CK-33 nothing ever had.

The WORKER credential (`R2_WORKER_*`, Object Read & Write on its buckets)
is the third type, `WorkerClient` (CK-35): it reads quarantine, and since
CK-36 writes published (`put_published_object` — the one write into the
bucket readers are served from) and deletes originals — and since CK-54
DELETES PUBLISHED OBJECTS (`delete_published_object`), which until then no
credential in this product had ever been asked to do, because nothing had
ever destroyed a photograph's bytes. Since CK-114 it reaches a THIRD bucket,
the BACKUP: a copy of every photo's print-size (archival) layer, kept only to
put photos back after a failure on CoveyKeep's side, written before the
photo goes `ready` and deleted in the routine that destroys it. No other
credential reaches that bucket and no other process names it — the API's
two tokens are scoped to their one bucket each, and `Settings` has no field
for its name. It is built only from
`WorkerSettings`, which the web service never constructs, and the worker
never constructs the other two: the config split in config.py is what makes
"neither service holds the other's keys" (§11.1) structural rather than a
dashboard discipline. The quarantine object functions below accept the
UploadClient OR the WorkerClient (both credentials are scoped to that
bucket); the two presign functions accept only their own web type — the
worker has no caller to authorise and never mints a URL.

Structure, not discipline. The three client types are distinct, each
knowing exactly the bucket(s) its credential is scoped to; every function
here takes specific types and raises TypeError for any other; and there is
no module-level default client that could be any of them. Application code
never names a bucket — the client it holds already knows the only one(s) it
may touch. The raw botocore client is reachable as `.raw` for the
verifier's DELIBERATE wrong-bucket probes and for nothing in application
code.

A presigned URL is a bearer credential (record §9 — binding, restated here
because this is where it is minted):
  - short-lived: PRESIGN_TTL, one constant, never inline;
  - one object, one method: a PUT for one quarantine key with the body's
    Content-Length (and Content-Type) SIGNED INTO IT, so R2 itself rejects
    a body that differs (§6.6 — the size limit is signed, not trusted; a
    declared-size check at the endpoint alone would be a client-side check
    in a server-side costume); a GET for one published key;
  - issued only to a caller already authorised for the gathering — that
    authorisation is the endpoint's job (CK-34), never this module's,
    which is why nothing here takes a person or a gathering;
  - NEVER LOGGED, on any path, success or failure. It carries the Access
    Key ID and a valid signature (§11.3). The presigned result types
    redact the URL from their repr for the same reason: a repr lands in
    tracebacks, and a traceback lands in a log.

The two key layouts live here too. `quarantine_key` (CK-34) is the one
pure function of a media row's id that the intent endpoint signs a PUT for,
the confirm step HEADs, and the worker HEADs, reads and deletes — one home,
imported by both services, so the two can never compute different keys.
`published_key` (CK-36) is the same idea for the three derivative objects:
a pure function of the row id and the layer, so a re-processed photograph
overwrites its own keys and never leaves a second set behind (the publish
transaction's idempotency rests on it — ingest.py). The object functions
below still take a key rather than a row, because the verifier script
writes its own test object under its own key and must not look like a
photograph.

No router, no FastAPI import: the callers are api/media.py (the intent
endpoint and the confirm step, CK-34), services/ingest.py (the worker's
claim service, CK-35; the publish transaction, CK-36), api/covers.py and
services/cover_ingest.py (an uploaded cover's intent, confirm, URL and
ladder, CK-83b — `cover_quarantine_key` and `cover_published_key`, the
`covers/` keyspace), scripts/restore_from_backup.py (the backup's restore,
from a worker's Shell, CK-114), and the verifier script. botocore is
synchronous — presigning is pure computation (no network) and safe to call
from async code; the object operations below block on the network, and an
async caller runs them via asyncio.to_thread. Client construction loads the
S3 service model (tens of milliseconds); the endpoint phase decides how to
hold one per process — nothing here caches, so the two constructors stay
plain functions of their settings.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Optional, Union
from uuid import UUID

from app.models import MediaLayer

# THE SIGNING LIBRARY'S OWN DEBUG LOGGING PRINTS THE SIGNATURE (CK-36). At
# DEBUG, `botocore.auth` logs the canonical request (which carries the
# Access Key ID), the string to sign, and the hex signature itself, under
# a "Signature:" heading, for every request it signs — a presigned URL's
# bearer signature included. The application never runs at DEBUG, but
# "never logged on any path" cannot rest on nobody ever turning DEBUG on to
# chase a deploy, which is exactly when someone would. So the logger is
# pinned above DEBUG here, at import of the one home for R2 access: a
# `basicConfig(level=DEBUG)` sets the ROOT level and leaves this one alone.
# Found when the test suite's loggers were re-enabled (alembic's fileConfig
# had silenced this logger along with every other — CLAUDE.md Gotchas),
# which is why CK-34's never-log pins had never seen it; pinned by test in
# test_storage.py.
logging.getLogger("botocore.auth").setLevel(logging.INFO)
# AND ITS ROUTING LOGGER PRINTS THE BUCKET, THE OBJECT KEY AND THE ENDPOINT
# (CK-37). At DEBUG, `botocore.regions` logs the endpoint-provider input of
# every request it resolves — `{'Bucket': …, 'Key': 'media/<id>/web',
# 'Endpoint': …}` — presigns included. No credential in it, but on a read
# endpoint that mints a URL per photograph it is a per-request trail of
# which object was fetched, and an object key is something `last_error`
# and the worker's log lines are already forbidden to carry. Same clamp,
# same reason; found by the CK-37 read pin with the root logger at DEBUG.
logging.getLogger("botocore.regions").setLevel(logging.INFO)

from botocore.config import Config
from botocore.exceptions import ClientError
from botocore.session import get_session

# The two CLASSES only. The web settings singleton is imported lazily inside
# the two web factories below (CK-35): the worker imports this module for
# quarantine_key and its own client, and an import-time `settings` here would
# construct the web Settings — and demand the web credentials — in the one
# process that must never hold them.
from app.config import Settings, WorkerSettings

# How long a presigned URL stays valid — one constant for both methods (§9:
# short-lived). Fifteen minutes clears a 25MB photograph over a slow cellular
# link with room for the browser's own retries; a reader fetching a
# derivative needs seconds of it. If the read side ever wants its own
# number, split this deliberately; never inline a second value.
PRESIGN_TTL = timedelta(minutes=15)

# botocore treats these HTTP statuses / codes as "the object is not there"
# on a HEAD (no body, so the code is the bare status) and on a GET.
_ABSENT_CODES = {"404", "NoSuchKey", "NotFound"}

# The quarantine key prefix. The media row stores no key (schema-shape
# record §5): the original's key is DERIVED from the row id, so nothing can
# drift, and the bucket's lifecycle rule is bucket-wide so the layout is
# free. The prefix keeps a photograph's object visibly apart from the
# verifier's `verify-r2-credentials/` test objects in a bucket listing.
QUARANTINE_PREFIX = "uploads/"


def quarantine_key(media_id: UUID) -> str:
    """The quarantine object key for one media row — a pure function of the
    row's id and nothing else (no extension, no content type: the declared
    type is advisory until the worker reads the bytes, and a key that
    encoded it would be a second representation of a fact the row already
    holds). The intent endpoint, the confirm step, and the worker all
    derive the same key from the same id through this one function."""
    return f"{QUARANTINE_PREFIX}{media_id}"


# The published key prefix (CK-36). One prefix for every derivative of every
# photograph; the row id and the layer name complete it.
PUBLISHED_PREFIX = "media/"


def published_key(media_id: UUID, layer: MediaLayer) -> str:
    """The published object key for one layer of one photograph — a pure
    function of (row id, layer), with no extension and no content type,
    for the same reason quarantine_key carries none: the format is a fact
    the derivative row records (`content_type`), and a key that encoded it
    would change under a format change while the row would not. Being a
    pure function is what makes the worker's writes IDEMPOTENT: a retry
    after a crash writes the same three keys again and overwrites its own
    earlier attempt, never leaving a second set of objects to orphan."""
    return f"{PUBLISHED_PREFIX}{media_id}/{layer.value}"


def backup_key(media_id: UUID) -> str:
    """The BACKUP object key for one photograph (CK-114) — the published
    archival key, `media/<id>/archival`, in the other bucket. The one home,
    beside quarantine_key and published_key: the worker writes it before
    `ready`, the backup pass copies the published archival object to it, the
    destruction deletes it, and the restore script reads it back — and
    because it is the archival key itself, a restore copies a key to itself.
    A pure function of the row id, so a retry overwrites its own copy."""
    return published_key(media_id, MediaLayer.ARCHIVAL)


# Every backup write is INFREQUENT ACCESS, as the published archival layer
# is (media-layers record §4): a backup is read only to restore. Spelled as
# R2 spells it on the wire — the archival layer's own string, which
# processing.py names; this module never imports processing (Pillow), so the
# one spelling is pinned equal by test rather than imported.
BACKUP_STORAGE_CLASS = "STANDARD_IA"


# THE UPLOADED COVER'S KEYSPACE (CK-83b): one prefix, in BOTH buckets, of its
# own — never `uploads/` and never `media/` — so a cover picture's object is
# visibly apart from every photograph's in a listing, and an uploaded cover's
# presigned URL (whose path is the key) names no photograph. Nothing else
# changes for it: the quarantine bucket's 24-hour lifecycle rule is
# bucket-wide by design (pipeline record §6.3 — no prefix on that rule), and
# every R2 credential is scoped to a bucket, never a prefix (§11), so the
# keyspace needs nothing in a dashboard.
COVER_PREFIX = "covers/"

# The layers a cover has: a cover is never printed, so it has no archival.
COVER_LAYERS = frozenset({MediaLayer.WEB, MediaLayer.THUMBNAIL})


def cover_quarantine_key(cover_image_id: UUID) -> str:
    """The quarantine key of one uploaded cover's original — `covers/<id>`,
    a pure function of the `cover_images` row's id and nothing else, for the
    reasons `quarantine_key` gives. The cover upload route signs a PUT for
    it, the cover confirm HEADs it, and the worker reads and deletes it —
    all through this one function."""
    return f"{COVER_PREFIX}{cover_image_id}"


def cover_published_key(cover_image_id: UUID, layer: MediaLayer) -> str:
    """The published key of one layer of one uploaded cover —
    `covers/<id>/<layer>` — a pure function of (row id, layer), so the
    worker's writes are idempotent exactly as a photograph's are. Only the
    web and thumbnail layers exist for a cover; asking for any other is a
    bug, refused here before a key is made."""
    if layer not in COVER_LAYERS:
        raise ValueError(f"a cover has no {layer.value} layer")
    return f"{COVER_PREFIX}{cover_image_id}/{layer.value}"


def _client(access_key_id: str, secret_access_key: str, endpoint_url: str):
    """One botocore S3 client for one credential. Region "auto" is what R2
    signs against; path-style addressing keeps the URL shape identical on
    every S3-compatible endpoint (the verifier is also run against a local
    one). The two checksum settings are Cloudflare's own guidance for
    botocore >= 1.36, whose newer defaults add CRC32 trailers (aws-chunked
    encoding) to uploads and expect checksum headers on downloads — R2
    supports neither, and without `when_required` a plain put_object fails."""
    return get_session().create_client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        region_name="auto",
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


@dataclass(frozen=True, repr=False)
class UploadClient:
    """The upload credential, bound to the quarantine bucket. Knows no other
    bucket; the functions that accept it presign PUTs into, and read / HEAD /
    delete objects in, quarantine and nothing else."""

    raw: Any
    bucket: str

    def __repr__(self) -> str:
        # The bucket only — never the key id, never the endpoint.
        return f"UploadClient(bucket={self.bucket!r})"


@dataclass(frozen=True, repr=False)
class ServeClient:
    """The serve credential, bound to the published bucket. Knows no other
    bucket; the one function that accepts it presigns GETs from published."""

    raw: Any
    bucket: str

    def __repr__(self) -> str:
        return f"ServeClient(bucket={self.bucket!r})"


@dataclass(frozen=True, repr=False)
class WorkerClient:
    """The worker credential (CK-35), scoped to its buckets — the one
    credential that may move a photograph from quarantine to published
    (`put_published_object`, CK-36), the one that may delete a quarantined
    original, since CK-54 the one that may DESTROY a published derivative
    (`delete_published_object`), and since CK-114 the only one that reaches
    the BACKUP bucket at all. Knows the three buckets by name because its
    credential does; it is never accepted by either presign function."""

    raw: Any
    quarantine_bucket: str
    published_bucket: str
    backup_bucket: str

    def __repr__(self) -> str:
        return (
            f"WorkerClient(quarantine_bucket={self.quarantine_bucket!r}, "
            f"published_bucket={self.published_bucket!r}, "
            f"backup_bucket={self.backup_bucket!r})"
        )


def _web_settings() -> Settings:
    # Resolved on call, never at import (see the import comment above).
    from app.config import settings

    return settings


def upload_client(settings: Optional[Settings] = None) -> UploadClient:
    """Build the upload-credential client from the web settings. Nothing
    caches it."""
    settings = settings or _web_settings()
    return UploadClient(
        raw=_client(
            settings.r2_upload_access_key_id,
            settings.r2_upload_secret_access_key,
            settings.r2_endpoint_url,
        ),
        bucket=settings.r2_bucket_quarantine,
    )


def serve_client(settings: Optional[Settings] = None) -> ServeClient:
    """Build the serve-credential client from the web settings. Nothing
    caches it."""
    settings = settings or _web_settings()
    return ServeClient(
        raw=_client(
            settings.r2_serve_access_key_id,
            settings.r2_serve_secret_access_key,
            settings.r2_endpoint_url,
        ),
        bucket=settings.r2_bucket_published,
    )


def worker_client(settings: WorkerSettings) -> WorkerClient:
    """Build the worker-credential client from the WORKER settings — the
    argument is required and typed, because there is no worker singleton to
    default to and the web Settings could never supply it (they have no
    field for the worker credential, by construction). Nothing caches it."""
    if not isinstance(settings, WorkerSettings):
        raise TypeError(
            "worker_client takes WorkerSettings: the worker credential lives in "
            f"the worker's own environment and nowhere else (got {settings.__class__.__name__})"
        )
    return WorkerClient(
        raw=_client(
            settings.r2_worker_access_key_id,
            settings.r2_worker_secret_access_key,
            settings.r2_endpoint_url,
        ),
        quarantine_bucket=settings.r2_bucket_quarantine,
        published_bucket=settings.r2_bucket_published,
        backup_bucket=settings.r2_bucket_backup,
    )


@dataclass(frozen=True, repr=False)
class PresignedUpload:
    """A presigned PUT: the URL, and the exact headers the uploader must send
    — R2 rejects the request if either differs from what was signed. A
    browser sets Content-Length from the body itself (it is a forbidden
    header name for scripts), which is precisely why the signed value must
    equal the file's real size. The repr never shows the URL."""

    url: str
    method: str
    headers: dict[str, str]
    expires_in: int

    def __repr__(self) -> str:
        return (
            f"PresignedUpload(method={self.method!r}, headers={self.headers!r}, "
            f"expires_in={self.expires_in}, url=<redacted>)"
        )


@dataclass(frozen=True, repr=False)
class PresignedRead:
    """A presigned GET for one published object. The repr never shows the URL."""

    url: str
    method: str
    expires_in: int

    def __repr__(self) -> str:
        return f"PresignedRead(method={self.method!r}, expires_in={self.expires_in}, url=<redacted>)"


def _require_upload(client: object, what: str) -> UploadClient:
    if not isinstance(client, UploadClient):
        raise TypeError(
            f"{what} takes the UploadClient: quarantine is touched by the upload "
            f"credential and nothing else (got {client.__class__.__name__})"
        )
    return client


def _require_serve(client: object, what: str) -> ServeClient:
    if not isinstance(client, ServeClient):
        raise TypeError(
            f"{what} takes the ServeClient: published media is served by the serve "
            f"credential and nothing else (got {client.__class__.__name__})"
        )
    return client


def _require_worker(client: object, what: str) -> WorkerClient:
    """The WorkerClient alone: the one write into the published bucket
    belongs to the one credential scoped to write there. The UploadClient
    cannot (quarantine only) and the ServeClient must not (read only, and
    the verifier proves the bucket refuses it) — both are refused here
    before any request is made."""
    if not isinstance(client, WorkerClient):
        raise TypeError(
            f"{what} takes the WorkerClient: the published bucket is written by the "
            f"worker credential and nothing else (got {client.__class__.__name__})"
        )
    return client


def _require_quarantine(client: object, what: str) -> tuple[Any, str]:
    """(raw client, quarantine bucket) for a credential scoped to quarantine:
    the UploadClient (the web service confirming an upload landed) or the
    WorkerClient (the worker reading what it will process). The ServeClient
    is refused here as it always was — its credential cannot read that
    bucket, and this function must not let application code try."""
    if isinstance(client, UploadClient):
        return client.raw, client.bucket
    if isinstance(client, WorkerClient):
        return client.raw, client.quarantine_bucket
    raise TypeError(
        f"{what} takes the UploadClient or the WorkerClient: quarantine is touched "
        f"by a credential scoped to it and nothing else (got {client.__class__.__name__})"
    )


def presign_upload(
    upload: UploadClient, *, key: str, content_length: int, content_type: str
) -> PresignedUpload:
    """A presigned PUT into quarantine for ONE key, with the body's size and
    type signed in. `key` is the quarantine key derived from the media row's
    id — the derivation belongs beside the row's creator (CK-34) and the
    worker computes the same one; this module takes the key it is given."""
    upload = _require_upload(upload, "presign_upload")
    if not key:
        raise ValueError("key must not be empty")
    if content_length <= 0:
        raise ValueError("content_length must be positive")
    if not content_type:
        raise ValueError("content_type must not be empty")
    expires_in = int(PRESIGN_TTL.total_seconds())
    url = upload.raw.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": upload.bucket,
            "Key": key,
            # Serialised as the Content-Length / Content-Type headers of the
            # request being signed, so both land in X-Amz-SignedHeaders: a
            # body of any other length, or another declared type, fails the
            # signature at R2 (§6.6). This is the size limit being enforced
            # by the object store rather than trusted from the client.
            "ContentLength": content_length,
            "ContentType": content_type,
        },
        ExpiresIn=expires_in,
        HttpMethod="PUT",
    )
    # DO NOT LOG `url` — not here, not in the caller, not on a failure path.
    # It is a bearer credential for one write into the bucket that holds
    # unprocessed photographs, valid for PRESIGN_TTL to whoever holds it.
    return PresignedUpload(
        url=url,
        method="PUT",
        headers={"Content-Length": str(content_length), "Content-Type": content_type},
        expires_in=expires_in,
    )


def presign_read(serve: ServeClient, *, key: str) -> PresignedRead:
    """A presigned GET from published for ONE key. Never for a quarantine key
    — this function cannot name that bucket, and the credential it signs
    with cannot read it (the verifier proves the second half)."""
    serve = _require_serve(serve, "presign_read")
    if not key:
        raise ValueError("key must not be empty")
    expires_in = int(PRESIGN_TTL.total_seconds())
    url = serve.raw.generate_presigned_url(
        "get_object",
        Params={"Bucket": serve.bucket, "Key": key},
        ExpiresIn=expires_in,
        HttpMethod="GET",
    )
    # DO NOT LOG `url` — a bearer credential for one read, carrying the
    # serve Access Key ID and a valid signature (§11.3).
    return PresignedRead(url=url, method="GET", expires_in=expires_in)


QuarantineClient = Union[UploadClient, WorkerClient]


def head_quarantine_object(client: QuarantineClient, *, key: str) -> Optional[tuple[int, str]]:
    """(size in bytes, content type) of a quarantine object, or None when no
    such object exists. The confirm step's question (CK-34): did the bytes
    the intent signed for actually land? And the worker's first question
    (CK-35): are they still there? Blocks on the network."""
    raw, bucket = _require_quarantine(client, "head_quarantine_object")
    try:
        response = raw.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in _ABSENT_CODES:
            return None
        raise
    return int(response["ContentLength"]), str(response.get("ContentType", ""))


def read_quarantine_object(client: QuarantineClient, *, key: str) -> bytes:
    """The bytes of a quarantine object. The upload credential can read what
    it wrote (§3's honest bound); the verifier reads its own test object back
    through this; the worker reads what it decodes (CK-36). A missing object
    raises the ClientError botocore raises for it (NoSuchKey) — the worker
    classifies it, because between its HEAD and this GET the lifecycle rule
    may have taken the object. Blocks on the network."""
    raw, bucket = _require_quarantine(client, "read_quarantine_object")
    response = raw.get_object(Bucket=bucket, Key=key)
    return response["Body"].read()


def delete_quarantine_object(client: QuarantineClient, *, key: str) -> None:
    """Delete one quarantine object — and DELETING AN ABSENT OBJECT IS A
    SUCCESS, never an error (CK-36). R2 answers a delete of a missing key
    with 204, and this function makes the rule explicit rather than
    inherited: should any S3-compatible store answer 404 instead, that is
    swallowed here too. The reason is a measured fact, not a nicety — Render
    brings a replacement worker up ~61 seconds before signalling the old one
    (CK-35's check (cw)), and `FOR UPDATE SKIP LOCKED` protects the row, not
    a delete a slow-dying predecessor issues against the bucket. Called by
    the worker after the publish transaction has committed, and after a
    dead-letter has committed — never before either. Blocks on the network."""
    raw, bucket = _require_quarantine(client, "delete_quarantine_object")
    try:
        raw.delete_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in _ABSENT_CODES:
            return
        raise


def put_published_object(
    worker: WorkerClient, *, key: str, body: bytes, content_type: str, storage_class: str
) -> None:
    """Write one derivative object into the PUBLISHED bucket (CK-36) — the
    only write that bucket ever receives, and only the WorkerClient may make
    it. The storage class is set per object at write time (media-layers
    record §4: archival on Infrequent Access, web and thumbnail on Standard)
    and is the string the derivative row records verbatim. Overwrites an
    existing object under the same key without complaint — the key is a
    pure function of the row and the layer (published_key), which is what
    makes a re-processed photograph overwrite itself rather than orphan its
    earlier attempt. Blocks on the network."""
    worker = _require_worker(worker, "put_published_object")
    if not key:
        raise ValueError("key must not be empty")
    if not body:
        raise ValueError("body must not be empty")
    if not content_type:
        raise ValueError("content_type must not be empty")
    if not storage_class:
        raise ValueError("storage_class must not be empty")
    worker.raw.put_object(
        Bucket=worker.published_bucket,
        Key=key,
        Body=body,
        ContentType=content_type,
        ContentLength=len(body),
        StorageClass=storage_class,
    )


def delete_published_object(worker: WorkerClient, *, key: str) -> None:
    """Delete one derivative object from the PUBLISHED bucket (CK-54) — the
    FIRST function in this product that destroys a photograph's stored
    bytes. Until it existed, "remove" meant `publication_state = 'removed'`
    and the three layers stayed in R2 forever (the bin record's Context,
    verified in the code before it was written).

    THE GUARD IS put_published_object's, for the same structural reason:
    only the WorkerClient may touch this bucket's contents, because its
    credential is the only one scoped to write there — the UploadClient
    cannot reach the bucket at all and the ServeClient is read-only, which
    CK-33's verifier proves against live R2. A destruction the web service
    could perform would be one the credential split no longer contains.

    DELETING AN ABSENT OBJECT IS A SUCCESS, never an error — the rule
    delete_quarantine_object states, and here it is not a nicety but what
    makes the RETRY SAFE. The destruction routine deletes the objects
    BEFORE it commits `destroyed` (services/ingest.py says why that order
    inverts the publish transaction's), so a crash between the deletes and
    the commit leaves a `destroying` row whose objects are already gone;
    the next claim deletes them again and finds nothing, and that is the
    ordinary path rather than an edge case. R2 answers a delete of a
    missing key with 204 anyway; the swallow below makes the guarantee
    ours rather than the store's. Blocks on the network."""
    worker = _require_worker(worker, "delete_published_object")
    if not key:
        raise ValueError("key must not be empty")
    try:
        worker.raw.delete_object(Bucket=worker.published_bucket, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in _ABSENT_CODES:
            return
        raise


# --- THE BACKUP BUCKET (CK-114) ---------------------------------------------------
#
# A copy of every photo's print-size (archival) layer, in a private bucket the
# WORKER alone reaches: no CORS, no public access, no lifecycle rule — nothing
# in it expires by age; a copy lives exactly as long as its photo. It exists
# for CoveyKeep's own failures (a dashboard slip, an incident, a damaged
# object), never a person's: the destruction routine deletes a photo's copy at
# the same moment as its three published objects (services/ingest.py), so it
# is never a way back to a photo someone deleted. Every function below takes
# the WorkerClient and nothing else — the API holds no client that knows the
# bucket, and its two credentials are scoped away from it besides. The
# published-side reads beside them are the worker's too: the backup pass
# copies the published archival object, and the restore script checks and
# puts back published layers, from a worker's Shell.


def _absent(exc: ClientError) -> bool:
    return exc.response.get("Error", {}).get("Code") in _ABSENT_CODES


def put_backup_object(worker: WorkerClient, *, key: str, body: bytes, content_type: str) -> None:
    """Write one photo's backup copy into the BACKUP bucket — always at
    BACKUP_STORAGE_CLASS (Infrequent Access), never a caller's choice: a
    backup is read only to restore. Overwrites an existing copy under the
    same key, which is a pure function of the photo (backup_key), so a retry
    rewrites its own copy rather than orphaning one. Blocks on the network."""
    worker = _require_worker(worker, "put_backup_object")
    if not key:
        raise ValueError("key must not be empty")
    if not body:
        raise ValueError("body must not be empty")
    if not content_type:
        raise ValueError("content_type must not be empty")
    worker.raw.put_object(
        Bucket=worker.backup_bucket,
        Key=key,
        Body=body,
        ContentType=content_type,
        ContentLength=len(body),
        StorageClass=BACKUP_STORAGE_CLASS,
    )


def head_backup_object(worker: WorkerClient, *, key: str) -> Optional[int]:
    """The size in bytes of one backup copy, or None when there is none.
    Blocks on the network."""
    worker = _require_worker(worker, "head_backup_object")
    try:
        response = worker.raw.head_object(Bucket=worker.backup_bucket, Key=key)
    except ClientError as exc:
        if _absent(exc):
            return None
        raise
    return int(response["ContentLength"])


def read_backup_object(worker: WorkerClient, *, key: str) -> bytes:
    """The bytes of one backup copy — the restore's one source. A missing
    copy raises the ClientError botocore raises for it. Blocks on the
    network."""
    worker = _require_worker(worker, "read_backup_object")
    return worker.raw.get_object(Bucket=worker.backup_bucket, Key=key)["Body"].read()


def delete_backup_object(worker: WorkerClient, *, key: str) -> None:
    """Delete one backup copy — and DELETING AN ABSENT COPY IS A SUCCESS, the
    rule delete_published_object states and for the same reason: the
    destruction deletes BEFORE it commits `destroyed`, so a retry over a copy
    already gone is the ordinary path, and a photo that was never backed up
    (the pass had not reached it) is destroyed all the same. Everything else
    raises. Blocks on the network."""
    worker = _require_worker(worker, "delete_backup_object")
    if not key:
        raise ValueError("key must not be empty")
    try:
        worker.raw.delete_object(Bucket=worker.backup_bucket, Key=key)
    except ClientError as exc:
        if _absent(exc):
            return
        raise


def read_published_object(worker: WorkerClient, *, key: str) -> bytes:
    """The bytes of one published object, through the WORKER credential — the
    backup pass's read of the print-size copy it backs up. (The API serves a
    published object only by a presigned GET through the serve credential;
    this is the worker reading what it wrote.) Blocks on the network."""
    worker = _require_worker(worker, "read_published_object")
    return worker.raw.get_object(Bucket=worker.published_bucket, Key=key)["Body"].read()


def head_published_object(worker: WorkerClient, *, key: str) -> Optional[int]:
    """The size in bytes of one published object, or None when it is not
    there — the restore script's question, under the photo's lock, before it
    puts a layer back. Blocks on the network."""
    worker = _require_worker(worker, "head_published_object")
    try:
        response = worker.raw.head_object(Bucket=worker.published_bucket, Key=key)
    except ClientError as exc:
        if _absent(exc):
            return None
        raise
    return int(response["ContentLength"])


def _list(raw: Any, bucket: str) -> dict[str, int]:
    """Every object under the photographs' keyspace (`media/`) in one bucket,
    key to size, page by page. Never `covers/`: an uploaded cover is not a
    photograph and has no backup (CK-114, THE DESIGN F)."""
    found: dict[str, int] = {}
    params: dict[str, Any] = {"Bucket": bucket, "Prefix": PUBLISHED_PREFIX}
    while True:
        page = raw.list_objects_v2(**params)
        for item in page.get("Contents", []):
            found[item["Key"]] = int(item["Size"])
        if not page.get("IsTruncated"):
            return found
        params = {**params, "ContinuationToken": page["NextContinuationToken"]}


def list_backup_objects(worker: WorkerClient) -> dict[str, int]:
    """Every backup copy, key to size — the restore script's `--check`.
    Blocks on the network, one request a thousand keys."""
    worker = _require_worker(worker, "list_backup_objects")
    return _list(worker.raw, worker.backup_bucket)


def list_published_objects(worker: WorkerClient) -> dict[str, int]:
    """Every published photograph object, key to size — the restore script's
    `--check`. Blocks on the network, one request a thousand keys."""
    worker = _require_worker(worker, "list_published_objects")
    return _list(worker.raw, worker.published_bucket)

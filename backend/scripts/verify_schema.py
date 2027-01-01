"""Verify a database's schema shape against what the migrations claim to build.

READ-ONLY, by construction and by intent. Every statement is a SELECT; the
connection additionally sets `default_transaction_read_only=on`, so a write
that slipped in would be rejected by the server rather than by this comment.
Nothing here prints a personal-data column — only counts, table names, and
column names.

Why a committed script instead of ad-hoc SQL (CK-13.1): this connects to a
database holding real email addresses. Ad-hoc SQL is written once under
pressure and reviewed by nobody; a script is reviewable, repeatable, and can be
re-run after every future migration.

Usage (from the repo root or backend/):

    python backend/scripts/verify_schema.py

Target selection:
    VERIFY_DATABASE_URL   if set, the database to verify (Render's EXTERNAL
                          connection string when checking a deploy)
    otherwise             the app's own DATABASE_URL — from the process
                          environment (the Render Web Shell route, where no
                          .env exists), else backend/.env

**The credential is supplied by environment variable and never persisted.**
Do not put a deployed connection string in .env, .env.example, render.yaml, a
test fixture, a commit, or this file. In PowerShell:

    $env:VERIFY_DATABASE_URL = Read-Host "Render external connection string"

(`Read-Host` keeps it out of PSReadLine's on-disk history; a pasted inline
assignment would not.)

Exit code is 0 only if every assertion passed.
"""

from __future__ import annotations

import asyncio
import os
import sys
import urllib.parse
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

try:
    # Imported to REUSE the app's postgresql:// -> postgresql+asyncpg://
    # normalisation rather than reimplement it. Importing `settings` from
    # app.config constructs the web settings singleton (lazily on that
    # import since CK-35), so the required env surface must be present - in
    # the process environment or backend/.env - the same precondition
    # uvicorn and alembic already have.
    from app.config import Settings, settings as app_settings
except Exception as exc:  # pragma: no cover - operator-facing guidance
    raise SystemExit(
        f"Could not load app.config ({exc.__class__.__name__}). "
        "The required env surface must be present in the process environment "
        "or backend/.env - see backend/.env.example."
    )

# The migration revision this verifier is written against.
EXPECTED_REVISION = "0048"

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}


def _database_url_source() -> str:
    """Where Settings found DATABASE_URL: the process environment (Render's
    Web Shell, or an exported shell) outranks backend/.env, so check it first."""
    if any(name.upper() == "DATABASE_URL" for name in os.environ):
        return "process environment"
    if (BACKEND_DIR / ".env").exists():
        return "backend/.env"
    return "unknown"


class Checks:
    """A pass/fail tally that prints as it goes."""

    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        if ok:
            self.passed += 1
            print(f"PASS  {label}")
        else:
            self.failed += 1
            print(f"FAIL  {label}" + (f"  --  {detail}" if detail else ""))
        return ok

    def info(self, label: str, value: object) -> None:
        print(f"INFO  {label}: {value}")


def resolve_target() -> tuple[str, dict, list[str]]:
    """Return (sqlalchemy_url, connect_args, notes).

    The URL itself is never printed - it is a live credential. `notes` holds
    the operator-facing lines: which env var supplied the target, the TLS mode,
    and any query parameters dropped (names only).

    The TLS handling is the confusing part of verifying a deploy. Render's
    INTERNAL URL - the one config.py already normalises for the running app,
    and the one the Web Shell route sees in the process environment - carries
    no sslmode and connects fine (this script still asks for TLS on it, as
    on any remote host - see the branch below). The EXTERNAL URL requires
    TLS and is handed out in libpq form, often with `?sslmode=require`. asyncpg has no `sslmode` parameter (it takes `ssl`),
    and SQLAlchemy forwards leftover query parameters to the driver as keyword
    arguments - so passing the external URL through unchanged fails with an
    unexpected-keyword TypeError rather than anything that mentions SSL. Every
    query parameter is therefore dropped from the URL and TLS is passed through
    connect_args instead.
    """
    raw = os.environ.get("VERIFY_DATABASE_URL")
    source = "VERIFY_DATABASE_URL"
    if not raw:
        raw = app_settings.database_url
        # Report where the fallback actually came from (CK-33): on Render's
        # Web Shell there is no .env — the value is in the process
        # environment, which pydantic-settings reads ahead of the file.
        source = f"DATABASE_URL ({_database_url_source()})"

    url = Settings._force_asyncpg_scheme(raw.strip())

    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    sslmode = next((v for k, v in query if k.lower() == "sslmode"), None)

    connect_args: dict = {
        # Belt and braces on top of "every statement below is a SELECT": the
        # server rejects a write on this connection outright.
        "server_settings": {
            "application_name": "covey-keep-verify-schema",
            "default_transaction_read_only": "on",
        }
    }

    if sslmode:
        # asyncpg speaks the same vocabulary as libpq's sslmode, just under a
        # different argument name.
        if sslmode.lower() != "disable":
            connect_args["ssl"] = sslmode.lower()
        tls = sslmode.lower()
    elif (parts.hostname or "") not in LOCAL_HOSTS:
        # A remote host with no sslmode given — Render's EXTERNAL endpoint
        # (which refuses plaintext) and equally its INTERNAL host, the one
        # the Web Shell route reaches through DATABASE_URL: this branch asks
        # asyncpg for TLS on both, so the Web Shell connection is encrypted
        # too, not merely "inside Render's network". Only a local host
        # connects in the clear.
        connect_args["ssl"] = "require"
        tls = "require (defaulted for a remote host)"
    else:
        tls = "off (local host)"

    notes = [f"source: {source}", f"TLS: {tls}"]
    dropped = sorted({k for k, _ in query})
    if dropped:
        # Names only - never the values, and never the URL.
        notes.append("dropped URL parameters (handled via connect_args): " + ", ".join(dropped))

    cleaned = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", parts.fragment))
    return cleaned, connect_args, notes


async def load_schema(conn) -> tuple[set[str], dict[str, dict[str, bool]], set[str]]:
    """Read table names, column nullability, and CHECK-constraint names."""
    tables = {
        row[0]
        for row in (
            await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
                )
            )
        ).all()
    }

    columns: dict[str, dict[str, bool]] = {}
    for table_name, column_name, is_nullable in (
        await conn.execute(
            text(
                "SELECT table_name, column_name, is_nullable "
                "FROM information_schema.columns WHERE table_schema = 'public'"
            )
        )
    ).all():
        columns.setdefault(table_name, {})[column_name] = is_nullable == "YES"

    checks = {
        row[0]
        for row in (
            await conn.execute(
                text(
                    "SELECT c.conname FROM pg_constraint c "
                    "JOIN pg_namespace n ON n.oid = c.connamespace "
                    "WHERE c.contype = 'c' AND n.nspname = 'public'"
                )
            )
        ).all()
    }
    return tables, columns, checks


async def scalar(conn, sql: str) -> int:
    return (await conn.execute(text(sql))).scalar_one()


async def enum_labels(conn, typname: str) -> list[str]:
    """A Postgres enum's labels in sort order. Read from pg_enum because
    Alembic's autogenerate never diffs enum labels — a label missing on a
    deployed database is invisible to `alembic check`."""
    return [
        row[0]
        for row in (
            await conn.execute(
                text(
                    "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON e.enumtypid = t.oid "
                    "WHERE t.typname = :t ORDER BY e.enumsortorder"
                ),
                {"t": typname},
            )
        ).all()
    ]


async def fk_rule(conn, conname: str):
    """(referenced table, delete rule) for a named FK, or None. confdeltype
    is a "char" — cast to text so the driver hands back a string ('a' = NO
    ACTION, 'c' = CASCADE, 'n' = SET NULL), not bytes."""
    return (
        await conn.execute(
            text(
                "SELECT confrelid::regclass::text, confdeltype::text FROM pg_constraint "
                "WHERE conname = :c AND contype = 'f'"
            ),
            {"c": conname},
        )
    ).first()


async def pk_columns(conn, conname: str):
    """The columns of a named PRIMARY KEY constraint, in key order, or None
    when no such constraint exists — read with .all() and collapsed to
    None on empty, so a missing constraint FAILs the assertion that reads
    it rather than passing vacuously (CK-68)."""
    rows = (
        await conn.execute(
            text(
                "SELECT a.attname FROM pg_constraint c "
                "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
                "WHERE c.conname = :n AND c.contype = 'p' "
                "ORDER BY array_position(c.conkey, a.attnum)"
            ),
            {"n": conname},
        )
    ).all()
    return [row[0] for row in rows] or None


async def column_type_and_default(conn, table: str, column: str):
    """(data_type, column_default) for one column, or None when the column
    is missing — read with .first() so a missing column FAILs the assertion
    that reads it rather than passing vacuously over an empty result."""
    return (
        await conn.execute(
            text(
                "SELECT data_type, column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        )
    ).first()


async def index_shape(conn, name: str):
    """(table, indexdef) for one named index in the public schema, or None
    when it is missing - read with .first() so a missing index FAILs the
    assertion that reads it rather than passing vacuously."""
    return (
        await conn.execute(
            text(
                "SELECT tablename, indexdef FROM pg_indexes "
                "WHERE schemaname = 'public' AND indexname = :n"
            ),
            {"n": name},
        )
    ).first()


def assert_columns(
    ck: Checks,
    columns: dict[str, dict[str, bool]],
    table: str,
    *,
    present: tuple[str, ...] = (),
    absent: tuple[str, ...] = (),
    not_null: tuple[str, ...] = (),
    nullable: tuple[str, ...] = (),
) -> None:
    cols = columns.get(table)
    if cols is None:
        ck.check(False, f"{table}: table exists", "table missing, so its columns cannot be checked")
        return
    for column in present:
        ck.check(column in cols, f"{table}.{column} exists")
    for column in absent:
        ck.check(column not in cols, f"{table}.{column} is gone", "column still present")
    for column in not_null:
        if column in cols:
            ck.check(not cols[column], f"{table}.{column} is NOT NULL", "column is nullable")
        else:
            ck.check(False, f"{table}.{column} is NOT NULL", "column missing")
    for column in nullable:
        if column in cols:
            ck.check(cols[column], f"{table}.{column} is nullable", "column is NOT NULL")
        else:
            ck.check(False, f"{table}.{column} is nullable", "column missing")


async def verify(conn, ck: Checks) -> None:
    tables, columns, check_constraints = await load_schema(conn)

    # --- Migration head ----------------------------------------------------
    print("\n-- migration head --")
    if "alembic_version" in tables:
        # Read it as a list, not scalar_one(): an empty table (never migrated)
        # and multiple rows (divergent heads) are both real deployment
        # pathologies, and each deserves a legible failure rather than a
        # traceback from the verifier itself.
        revisions = (
            (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalars().all()
        )
        ck.check(
            list(revisions) == [EXPECTED_REVISION],
            f"alembic_version is at {EXPECTED_REVISION}",
            f"found {sorted(revisions)!r}" if revisions else "alembic_version is empty",
        )
    else:
        ck.check(False, "alembic_version table exists", "no alembic_version table")

    # --- Keeper spine, structural (0008) -----------------------------------
    print("\n-- keeper spine tables (0008/0009; the kept relation dropped at 0023) --")
    for table in ("accounts", "gatherings", "occurrences", "gathering_invitations"):
        ck.check(table in tables, f"table {table} exists", "missing")
    # The old kept relation went at 0023 (CK-49c), after the guarded re-run of
    # 0022's backfill; its absence is not asserted by name here — the head
    # assertion above is the proof (0023 drops it in the same transaction
    # that stamps the version), and the extinction grep stays at zero.
    for table in ("events", "event_series"):
        ck.check(table not in tables, f"table {table} is dropped", "table still exists")

    print("\n-- children re-pointed at occurrences --")
    for table in ("rsvps", "attendance_records", "item_slots", "item_claims"):
        assert_columns(ck, columns, table, present=("occurrence_id",), absent=("event_id",))

    print("\n-- posts and media hang on the gathering --")
    for table in ("posts", "media"):
        assert_columns(
            ck,
            columns,
            table,
            absent=("event_id",),
            not_null=("gathering_id",),
            nullable=("occurrence_id",),
        )
    # --- The media schema (0016, CK-32; 0017, CK-34) — extends this block
    # rather than opening a new one: the table has been here since 0001 and
    # the media arc AMENDS it (pipeline record §10). Rows exist since CK-34's
    # intent endpoint; the row count is informational below, and the
    # data-integrity checks further down are properties of whatever rows
    # exist, never counts (pending rows are reaped opportunistically). -----
    print("\n-- media: the status ladder (0016) --")
    # The media row IS the job (record §6.1): five rungs, in ladder order.
    media_status = await enum_labels(conn, "media_status")
    for label in ("pending_upload", "uploaded", "processing", "ready", "failed"):
        ck.check(label in media_status, f"media_status carries {label!r}", "label missing")
    # The destruction ladder (0025, CK-54) — a second job on the same row,
    # entered from `ready` and nowhere else. `destroying` mirrors
    # `processing` (claimable, retryable); `destroyed` mirrors `ready`
    # (terminal, and the layers are gone). A missing label here means the
    # pre-deploy migration did not reach 0025, and every destroy request
    # would 500 on an unknown enum value rather than refuse.
    for label in ("destroying", "destroyed"):
        ck.check(label in media_status, f"media_status carries {label!r}", "label missing")
    status_default = (
        await conn.execute(
            text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'media' "
                "AND column_name = 'status'"
            )
        )
    ).scalar()
    # 0001 defaulted status to 'processing'; under the ladder that default
    # would let an INSERT that omitted the rung be reclaimed by the worker
    # against an object never uploaded. A writer must state the rung.
    ck.check(
        status_default is None,
        "media.status has no server default (a writer states the rung)",
        f"default is {status_default!r}",
    )

    print("\n-- media: the job columns (0016) --")
    assert_columns(
        ck,
        columns,
        "media",
        not_null=("attempts",),
        nullable=("available_at", "claimed_at", "last_error"),
    )

    print("\n-- media: uploaded_at is stamped at confirm, never at intent (0017) --")
    # The row is born at intent (that instant is created_at); uploaded_at is
    # NULL until the confirm step verifies the object and moves the row to
    # `uploaded` — claimed_at's shape. 0001's NOT NULL DEFAULT now() would
    # stamp intent time under a name that says otherwise (CK-34).
    assert_columns(ck, columns, "media", nullable=("uploaded_at",))
    uploaded_at_default = (
        await conn.execute(
            text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'media' "
                "AND column_name = 'uploaded_at'"
            )
        )
    ).scalar()
    ck.check(
        uploaded_at_default is None,
        "media.uploaded_at has no server default (the confirm step stamps it)",
        f"default is {uploaded_at_default!r}",
    )

    print("\n-- media: the object columns live on the derivative rows (0016) --")
    # The photograph stores no object: key, class, and access time belong
    # to a stored object (a media_derivatives row), and the quarantine
    # original's key is derived from the row id, never stored. The two
    # upload facts are named for what they are — the 0001 names would carry
    # two readings beside media_derivatives.size_bytes.
    assert_columns(
        ck,
        columns,
        "media",
        absent=("storage_key", "storage_class", "last_accessed", "size_bytes", "content_type"),
        not_null=("upload_content_type", "upload_size_bytes"),
    )
    ck.check("media_derivatives" in tables, "table media_derivatives exists", "missing")
    assert_columns(
        ck,
        columns,
        "media_derivatives",
        not_null=("media_id", "layer", "storage_key", "content_type", "size_bytes", "storage_class"),
        nullable=("last_accessed",),
        # THE BINDING (media-layers record §8, consent record §1): no
        # per-layer lifecycle, ever. The three layers share the ONE
        # publication_state on media and die as a unit; a phase that adds
        # any of these here is adding the two-places-that-can-disagree
        # defect CK-13 spent a phase removing. Assert the absence so it
        # cannot be added quietly.
        absent=("publication_state", "removed_at", "status", "deleted_at"),
    )
    media_layer = await enum_labels(conn, "media_layer")
    for label in ("archival", "web", "thumbnail"):
        ck.check(label in media_layer, f"media_layer carries {label!r}", "label missing")
    derivative_fk = await fk_rule(conn, "fk_media_derivatives_media_id")
    ck.check(
        derivative_fk is not None and derivative_fk[0] == "media",
        "media_derivatives.media_id references media",
        "FK missing or pointing elsewhere",
    )
    ck.check(
        derivative_fk is not None and derivative_fk[1] == "c",
        "derivative rows are deleted with their photograph (ON DELETE CASCADE)",
        f"delete rule is {derivative_fk[1]!r}" if derivative_fk else "FK missing",
    )
    unique_constraints = {
        row[0]
        for row in (
            await conn.execute(
                text(
                    "SELECT c.conname FROM pg_constraint c "
                    "JOIN pg_namespace n ON n.oid = c.connamespace "
                    "WHERE c.contype = 'u' AND n.nspname = 'public'"
                )
            )
        ).all()
    }
    # One row per layer per photograph; one object per row.
    for name in ("uq_media_derivatives_media_id_layer", "uq_media_derivatives_storage_key"):
        ck.check(name in unique_constraints, f"UNIQUE {name} exists", "constraint missing")

    print("\n-- media: the occurrence label no longer blocks a delete (0016) --")
    # The CK-30 dormant 500, closed for media by the phase that gives it a
    # surface: a label, never an owner — a removed date clears the label
    # and keeps the photograph. SET NULL, not CASCADE.
    label_fk = await fk_rule(conn, "fk_media_occurrence_id")
    ck.check(
        label_fk is not None and label_fk[0] == "occurrences",
        "media.occurrence_id references occurrences",
        "FK missing or pointing elsewhere",
    )
    ck.check(
        label_fk is not None and label_fk[1] == "n",
        "a removed date clears the photograph's label (ON DELETE SET NULL)",
        f"delete rule is {label_fk[1]!r}" if label_fk else "FK missing",
    )

    # --- Keeper lifecycle (0009) -------------------------------------------
    print("\n-- gatherings lifecycle columns (0009) --")
    assert_columns(
        ck,
        columns,
        "gatherings",
        present=(
            "created_by_account_id",
            # host_account_id: the admin column renamed at 0013 (CK-28) —
            # the same assertion, its subject renamed with the column.
            "host_account_id",
            "last_keeper_left_at",
            "memorial_decedent_name",
            "total_bytes",
        ),
        # account_id was renamed, not added alongside; archive_at/delete_at must
        # never exist — grace is DERIVED from last_keeper_left_at, never stored.
        absent=("account_id", "archive_at", "delete_at"),
    )

    print("\n-- gatherings updated_at (0010) --")
    # CK-16 made gatherings user-mutable; the stamp column follows the
    # people.updated_at precedent — nullable, stamped on patch.
    assert_columns(ck, columns, "gatherings", present=("updated_at",), nullable=("updated_at",))

    print("\n-- gatherings.photo_count: the quota's unit, maintained and unread (0024, CK-51a) --")
    # The count of the gathering's `ready` photographs - the same rung and
    # the same rows as total_bytes, incremented in the SAME UPDATE statement
    # (services/ingest.py step 4), backfilled once at 0024, READ BY NOTHING
    # until CK-51b (the deploy-window split, 0024's docstring). INTEGER,
    # NOT NULL, server default 0: every gathering starts at zero and the
    # writer only ever adds, so a default is right here where it was a
    # trap on media.status. Read with .first(), so a missing column FAILs.
    assert_columns(ck, columns, "gatherings", present=("photo_count",), not_null=("photo_count",))
    photo_count_shape = await column_type_and_default(conn, "gatherings", "photo_count")
    ck.check(
        photo_count_shape is not None and photo_count_shape[0] == "integer",
        "gatherings.photo_count is integer",
        "column missing" if photo_count_shape is None else f"type is {photo_count_shape[0]!r}",
    )
    ck.check(
        photo_count_shape is not None and photo_count_shape[1] == "0",
        "gatherings.photo_count defaults to 0 (a counter every row starts at zero)",
        "column missing" if photo_count_shape is None else f"default is {photo_count_shape[1]!r}",
    )

    print("\n-- gatherings: the publication gate inherits (0019, CK-41) --")
    # requires_approval is rung 1 of the publication ladder
    # (services/publication.py): the host's own answer, and NULL means
    # INHERIT — nobody decided, the lower rungs answer at publish time. So
    # the column is nullable (it was NOT NULL from 0008 to 0018 — this
    # assertion is the inversion), and it has NO server default: a default
    # firing on insert would decide on the host's behalf and defeat
    # inheritance, which is decision 22's point turned around — the server
    # default was never the product rule, and now there is none.
    assert_columns(ck, columns, "gatherings", nullable=("requires_approval",))
    gate_default = (
        await conn.execute(
            text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'gatherings' "
                "AND column_name = 'requires_approval'"
            )
        )
    ).scalar()
    ck.check(
        gate_default is None,
        "gatherings.requires_approval has no server default (NULL means inherit)",
        f"default is {gate_default!r}",
    )

    print("\n-- pending invitations (0011) --")
    # The CK-25 pending table: channel-agnostic (channel + destination, never
    # an email column), hashed-token-only, with the consumed/revoked state
    # stamps both nullable. Its rows are reaped opportunistically (CK-24), so
    # nothing here COUNTS them — shape and normalization only.
    ck.check(
        "gathering_invitations_pending" in tables,
        "table gathering_invitations_pending exists",
        "missing",
    )
    assert_columns(
        ck,
        columns,
        "gathering_invitations_pending",
        not_null=(
            "channel",
            "destination",
            "token_hash",
            "expires_at",
            "invited_by_person_id",
        ),
        nullable=("consumed_at", "revoked_at"),
        # The destination lives HERE, ephemerally — never as an email column
        # on gathering_invitations, and never as a pre-created people row.
        absent=("email", "person_id"),
    )

    print("\n-- rsvp surface (0012) --")
    # is_observer -> stay_included: a column named for a retired word is how
    # the confusion returns (participation-terminology record, 2026-09-02).
    # The visibility setting is a NOT NULL value on the gathering — the
    # list always has SOME visibility (it shared requires_approval's shape
    # until 0019 made that column nullable; this one stays NOT NULL).
    assert_columns(
        ck,
        columns,
        "rsvps",
        absent=("is_observer",),
        not_null=("stay_included",),
    )
    assert_columns(ck, columns, "gatherings", not_null=("rsvp_list_visibility",))

    print("\n-- rsvp companions replace the head counts (0014) --")
    # CK-29: store WHO, compute how many. The typed counts are gone — a typed
    # count can disagree with the list of names beside it, a computed one
    # cannot — and the row that CK-27 made mutable finally carries an
    # updated_at (nullable, NULL until first changed: the 0004/0010 shape).
    assert_columns(
        ck,
        columns,
        "rsvps",
        absent=("adult_count", "child_count"),
        present=("updated_at",),
        nullable=("updated_at",),
    )
    ck.check("rsvp_companions" in tables, "table rsvp_companions exists", "missing")
    assert_columns(
        ck,
        columns,
        "rsvp_companions",
        not_null=("rsvp_id", "position", "name"),
        # A companion is a NAME, never somebody the system knows — no person,
        # no account, no destination may ever appear here.
        absent=("person_id", "account_id", "email", "destination"),
    )
    # The FK is the deletion story: companion rows are third-party names an
    # attendee declared, and they die with their RSVP (ON DELETE CASCADE).
    companion_fk = (
        await conn.execute(
            text(
                # confdeltype is a "char" — cast to text so the driver hands
                # back a string ('c' = CASCADE), not bytes.
                "SELECT confrelid::regclass::text, confdeltype::text FROM pg_constraint "
                "WHERE conname = 'fk_rsvp_companions_rsvp_id' AND contype = 'f'"
            )
        )
    ).first()
    ck.check(
        companion_fk is not None and companion_fk[0] == "rsvps",
        "rsvp_companions.rsvp_id references rsvps",
        "FK missing or pointing elsewhere",
    )
    ck.check(
        companion_fk is not None and companion_fk[1] == "c",
        "companion rows are deleted with their RSVP (ON DELETE CASCADE)",
        f"delete rule is {companion_fk[1]!r}" if companion_fk else "FK missing",
    )

    print("\n-- rsvps follow their occurrence (0015) --")
    # CK-30: an RSVP to a date cannot outlive the date. The FK carries the
    # deletion story the handler used to be trusted to remember (a bare
    # delete against the old no-ondelete FK was an IntegrityError-turned-500,
    # live since CK-27); a deleted occurrence takes its RSVPs, whose
    # companions then cascade transitively through the 0014 FK above.
    rsvp_fk = (
        await conn.execute(
            text(
                "SELECT confrelid::regclass::text, confdeltype::text FROM pg_constraint "
                "WHERE conname = 'fk_rsvps_occurrence_id' AND contype = 'f'"
            )
        )
    ).first()
    ck.check(
        rsvp_fk is not None and rsvp_fk[0] == "occurrences",
        "rsvps.occurrence_id references occurrences",
        "FK missing or pointing elsewhere",
    )
    ck.check(
        rsvp_fk is not None and rsvp_fk[1] == "c",
        "rsvps are deleted with their occurrence (ON DELETE CASCADE)",
        f"delete rule is {rsvp_fk[1]!r}" if rsvp_fk else "FK missing",
    )

    print("\n-- groups steward -> admin rename (0009); the backup slot dropped (0034) --")
    # `backup_admin_person_id` was 0009's rename of 0001's backup steward,
    # RETIRED at CK-75 (the co-admin relation replaced it; this script
    # asserted it NULL on every row from CK-75 to CK-76), UNMAPPED at CK-76,
    # and DROPPED at 0034 (CK-77) — the contract step. The absence line here
    # REPLACES the NULL line that stood in the membership-integrity block.
    assert_columns(
        ck,
        columns,
        "groups",
        present=("admin_person_id",),
        absent=("steward_person_id", "backup_steward_person_id", "backup_admin_person_id"),
    )

    print("\n-- groups: the first surface (0021, CK-45) --")
    # The row became user-mutable at CK-45 (PATCH /groups/{id} renames it),
    # so it gains `updated_at` in the same phase — the 0004/0010/0014
    # precedent; adding one a phase late cost CK-28's check (bt) its
    # evidence. Nullable with no default: a never-renamed group has no
    # meaningful value, and a rename writes it or nothing does. The default
    # is read with .first() so a MISSING column is a FAIL here too, not a
    # vacuous pass over an empty result.
    assert_columns(ck, columns, "groups", nullable=("updated_at",))
    groups_updated_default = (
        await conn.execute(
            text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'groups' "
                "AND column_name = 'updated_at'"
            )
        )
    ).first()
    ck.check(
        groups_updated_default is not None and groups_updated_default[0] is None,
        "groups.updated_at has no server default (a rename writes it, or nothing does)",
        "column missing"
        if groups_updated_default is None
        else f"default is {groups_updated_default[0]!r}",
    )

    print("\n-- groups integrity (CK-45) --")
    if {"groups", "memberships", "capability_profiles"} <= tables:
        # (1) A group wears a profile of its OWN type. The failing write is
        # the rung-2 gate's exact failure mode: a TEAM group created against
        # the household profile — a group whose publication template belongs
        # to another kind of group. The create path checks it at its one
        # write site; this is the deployed backstop.
        mismatched_profiles = await scalar(
            conn,
            "SELECT count(*) FROM groups g "
            "JOIN capability_profiles p ON p.id = g.capability_profile_id "
            "WHERE p.group_type <> g.group_type",
        )
        ck.check(
            mismatched_profiles == 0,
            "every group's capability profile is of the group's own type",
            f"{mismatched_profiles} group(s) wearing a profile of another type",
        )
        # (2) Every group whose admin is set has a membership for that
        # admin. REPLACES CK-45's "every group has at least one membership"
        # at CK-75: an admin who is the only member may now leave, which
        # legitimately leaves a group with no membership at all (admin
        # NULL — the archive record §5's abandoned state), so that line
        # would fail on a correct state. This line still catches the CK-45
        # failure — a create path that committed the group before its
        # creator's membership (the ordering the creation transaction
        # exists to prevent) — and the CK-75 one: a hand-over to someone
        # who is not a member (the endpoint refuses it with not_a_member).
        admin_without_membership = await scalar(
            conn,
            "SELECT count(*) FROM groups g "
            "WHERE g.admin_person_id IS NOT NULL AND NOT EXISTS ("
            "SELECT 1 FROM memberships m "
            "WHERE m.group_id = g.id AND m.person_id = g.admin_person_id)",
        )
        ck.check(
            admin_without_membership == 0,
            "every group whose admin is set has a membership for that admin",
            f"{admin_without_membership} group(s) whose admin holds no membership row",
        )
        # DELIBERATELY NOT ASSERTED: "every group is HOUSEHOLD." True the
        # instant CK-45 ships and legitimately breakable by the phase that
        # admits TEAM (the CK-41 check (dy) precedent) — it is a check run
        # once, recorded in WORKING-ON-NOW, never a script that will fail
        # correctly later.
    else:
        ck.check(
            False, "groups integrity", "groups / memberships / capability_profiles missing"
        )

    print("\n-- groups: joining, co-admins, the link (0032, CK-75) --")
    # Four tables (decisions/2026-10-23-joining-a-group-and-co-admins.md §2,
    # §3, §6): the co-admin relation beside the one admin, keyed on the
    # PERSON (group administration is a person fact — CK-45 §3); the
    # emailed invitation to a group, 0011's shape re-targeted — a sibling
    # table, never a widened target; the group's link, with NO TOKEN COLUMN
    # (the token is derived from the row's id with the session secret, so a
    # leaked database yields no working link); and the join request, open
    # while undecided and ephemeral once decided. Every line is the 0032
    # shape read back from the catalog — the 0022 idiom. No delete rule on
    # any FK: nothing cascades from a person or a group (decision 15); the
    # deletion leg (services/groups.py) removes rows explicitly.
    ck.check("group_co_admins" in tables, "table group_co_admins exists", "table missing")
    assert_columns(
        ck,
        columns,
        "group_co_admins",
        not_null=("group_id", "person_id", "added_by_person_id", "created_at"),
    )
    co_admin_pk = await pk_columns(conn, "pk_group_co_admins")
    ck.check(
        co_admin_pk == ["group_id", "person_id"],
        "group_co_admins primary key is (group_id, person_id) — a person co-administers a group once",
        f"found {co_admin_pk!r}",
    )
    for table, column, target, conname in (
        ("group_co_admins", "group_id", "groups", "fk_group_co_admins_group_id"),
        ("group_co_admins", "person_id", "people", "fk_group_co_admins_person_id"),
        ("group_co_admins", "added_by_person_id", "people", "fk_group_co_admins_added_by_person_id"),
        ("group_invitations_pending", "group_id", "groups", "fk_group_invitations_pending_group_id"),
        ("group_invitations_pending", "invited_by_person_id", "people", "fk_group_invitations_pending_invited_by_person_id"),
        ("group_links", "group_id", "groups", "fk_group_links_group_id"),
        ("group_links", "created_by_person_id", "people", "fk_group_links_created_by_person_id"),
        ("group_join_requests", "group_id", "groups", "fk_group_join_requests_group_id"),
        ("group_join_requests", "person_id", "people", "fk_group_join_requests_person_id"),
        ("group_join_requests", "decided_by_person_id", "people", "fk_group_join_requests_decided_by_person_id"),
    ):
        fk = await fk_rule(conn, conname)
        ck.check(
            fk is not None and fk[0] == target,
            f"{table}.{column} references {target}",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"{table}.{column} has no delete rule (nothing cascades from a person or a group)",
            f"delete rule is {fk[1] if fk else None!r}",
        )
    co_admin_index = await index_shape(conn, "ix_group_co_admins_person_id")
    ck.check(
        co_admin_index is not None
        and co_admin_index[0] == "group_co_admins"
        and "(person_id)" in co_admin_index[1],
        "index ix_group_co_admins_person_id exists on group_co_admins.person_id",
        "index missing" if co_admin_index is None else f"found on {co_admin_index[0]!r}: {co_admin_index[1]}",
    )

    ck.check(
        "group_invitations_pending" in tables, "table group_invitations_pending exists", "table missing"
    )
    assert_columns(
        ck,
        columns,
        "group_invitations_pending",
        not_null=("channel", "destination", "token_hash", "expires_at", "invited_by_person_id"),
        nullable=("consumed_at", "revoked_at"),
        # The destination lives HERE, ephemerally — never as an email column
        # anywhere, and never as a pre-created people row (CK-25's rule).
        absent=("email", "person_id"),
    )
    token_hash_unique = await index_shape(conn, "uq_group_invitations_pending_token_hash")
    ck.check(
        token_hash_unique is not None and "UNIQUE" in token_hash_unique[1].upper(),
        "group_invitations_pending.token_hash is UNIQUE",
        "unique index missing" if token_hash_unique is None else token_hash_unique[1],
    )
    live_destination = await index_shape(conn, "uq_group_invitations_pending_live_destination")
    ck.check(
        live_destination is not None
        and "UNIQUE" in live_destination[1].upper()
        and "consumed_at IS NULL" in live_destination[1]
        and "revoked_at IS NULL" in live_destination[1],
        "uq_group_invitations_pending_live_destination is UNIQUE on (group_id, channel, destination) WHERE live",
        "index missing" if live_destination is None else live_destination[1],
    )

    ck.check("group_links" in tables, "table group_links exists", "table missing")
    assert_columns(
        ck,
        columns,
        "group_links",
        not_null=("group_id", "created_by_person_id", "created_at", "expires_at"),
        nullable=("revoked_at",),
        # NO TOKEN COLUMN, EVER (record §2): the token is derived, never
        # stored, so a leaked database admits nobody.
        absent=("token", "token_hash"),
    )
    live_link = await index_shape(conn, "uq_group_links_live")
    ck.check(
        live_link is not None
        and "UNIQUE" in live_link[1].upper()
        and "revoked_at IS NULL" in live_link[1],
        "uq_group_links_live is UNIQUE on (group_id) WHERE revoked_at IS NULL — at most one unrevoked link per group",
        "index missing" if live_link is None else live_link[1],
    )

    ck.check("group_join_requests" in tables, "table group_join_requests exists", "table missing")
    assert_columns(
        ck,
        columns,
        "group_join_requests",
        not_null=("group_id", "person_id", "created_at"),
        nullable=("decided_at", "outcome", "decided_by_person_id"),
    )
    outcome_labels = await enum_labels(conn, "join_request_outcome")
    ck.check(
        outcome_labels == ["approved", "declined"],
        "join_request_outcome carries exactly 'approved', 'declined'",
        f"found {outcome_labels!r}",
    )
    open_request = await index_shape(conn, "uq_group_join_requests_open")
    ck.check(
        open_request is not None
        and "UNIQUE" in open_request[1].upper()
        and "decided_at IS NULL" in open_request[1],
        "uq_group_join_requests_open is UNIQUE on (group_id, person_id) WHERE decided_at IS NULL",
        "index missing" if open_request is None else open_request[1],
    )

    print("\n-- group membership integrity (CK-75) --")
    # Guarded on the TABLES (the CK-43 lesson): at 0031 a query over a
    # relation that does not exist is a crash, not a FAIL.
    if {"groups", "memberships", "people", "group_co_admins", "group_join_requests"} <= tables:
        # (1) EVERY CO-ADMIN IS A MEMBER (record §6): the add names a
        # membership of the group, and leaving or removal deletes the
        # co-admin row with the membership. The failing write is a row
        # planted around the endpoints, or a removal that forgot the row.
        co_admin_not_member = await scalar(
            conn,
            "SELECT count(*) FROM group_co_admins c "
            "WHERE NOT EXISTS (SELECT 1 FROM memberships m "
            "WHERE m.group_id = c.group_id AND m.person_id = c.person_id)",
        )
        ck.check(
            co_admin_not_member == 0,
            "every co-admin holds a membership in the group",
            f"{co_admin_not_member} co-admin row(s) with no membership",
        )
        # (2) ADMIN AND CO-ADMIN ARE EXCLUSIVE: the add refuses the admin
        # (is_admin), a hand-over deletes the new admin's row, and the
        # deletion leg deletes the promoted successor's row. The failing
        # write is a hand-over or a promotion that did not clear the row.
        admin_as_co_admin = await scalar(
            conn,
            "SELECT count(*) FROM group_co_admins c "
            "JOIN groups g ON g.id = c.group_id "
            "WHERE g.admin_person_id = c.person_id",
        )
        ck.check(
            admin_as_co_admin == 0,
            "no co-admin row names its group's own admin (admin and co-admin are exclusive)",
            f"{admin_as_co_admin} co-admin row(s) naming the group's admin",
        )
        # (3) An anonymized person holds no role and no open request: the
        # deletion leg deletes both in the anonymization transaction, and
        # the add and the join refuse them afterwards.
        anonymized_co_admin = await scalar(
            conn,
            "SELECT count(*) FROM group_co_admins c "
            "JOIN people p ON p.id = c.person_id WHERE p.anonymized_at IS NOT NULL",
        )
        ck.check(
            anonymized_co_admin == 0,
            "no co-admin row names an anonymized person",
            f"{anonymized_co_admin} co-admin row(s) on a deleted account",
        )
        anonymized_request = await scalar(
            conn,
            "SELECT count(*) FROM group_join_requests r "
            "JOIN people p ON p.id = r.person_id "
            "WHERE r.decided_at IS NULL AND p.anonymized_at IS NOT NULL",
        )
        ck.check(
            anonymized_request == 0,
            "no open join request names an anonymized person",
            f"{anonymized_request} open request(s) from a deleted account",
        )
        # (4) THE RETIRED BACKUP SLOT — asserted NULL on every row from CK-75
        # to CK-76 (the co-admin relation replaced it; nothing ever wrote
        # it) and DROPPED at 0034 (CK-77): the "is gone" line in the 0009
        # block above replaced the NULL line that stood here.
        # DELIBERATELY NOT ASSERTED: "every group's keeper is its admin's
        # account." True of every group created through the API until the
        # first hand-over, and false the moment one happens — the keeper
        # does not move with the role (record §7). The backfill's count is
        # on 0032's INFO line, and check (jl) reads it once.
    else:
        ck.check(
            False,
            "group membership integrity",
            "groups / memberships / people / group_co_admins / group_join_requests missing",
        )

    print("\n-- the keeper shape (0022, CK-49a; the truth since CK-49b; alone since 0023) --")
    # Keeper model v2 §3.1 as columns: the shape 0022 left, which CK-49b made
    # the truth for quota, audience and the deletion lapse (every consumer
    # asks the resolver) and CK-49c's 0023 made the ONLY representation by
    # dropping the old relation. Three columns, all uuid, all
    # nullable (NULL is a state on each: the unkept rung; "belongs to no
    # group"), no server default (one would invent a keeper), each an FK
    # with no delete rule (an account is anonymized and never deleted, a
    # group is archived and never deleted — nothing cascades from either).
    # `owning_group_id` is WRITTEN since CK-76 (a gathering created in a
    # group); its own lines are the "a gathering in a group" block below.
    for table, column, target in (
        ("gatherings", "owning_group_id", "groups"),
        ("groups", "keeper_account_id", "accounts"),
        ("gatherings", "keeper_account_id", "accounts"),
    ):
        assert_columns(ck, columns, table, present=(column,), nullable=(column,))
        shape = await column_type_and_default(conn, table, column)
        ck.check(
            shape is not None and shape[0] == "uuid",
            f"{table}.{column} is uuid",
            "column missing" if shape is None else f"type is {shape[0]!r}",
        )
        ck.check(
            shape is not None and shape[1] is None,
            f"{table}.{column} has no server default (NULL is a state, never invented)",
            "column missing" if shape is None else f"default is {shape[1]!r}",
        )
        fk = await fk_rule(conn, f"fk_{table}_{column}")
        ck.check(
            fk is not None and fk[0] == target,
            f"{table}.{column} references {target}",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"{table}.{column} has no delete rule (nothing cascades from an account or a group)",
            f"delete rule is {fk[1] if fk else None!r}",
        )
    # THE CHECK — the record's structural guarantee, named so this script
    # and the downgrade can address it: a group gathering has no keeper of
    # its own (at most one of the two columns is set; both NULL is legal).
    ck.check(
        "ck_gatherings_group_gathering_has_no_keeper" in check_constraints,
        "CHECK ck_gatherings_group_gathering_has_no_keeper exists",
        "constraint missing",
    )

    print("\n-- the keeper-column indexes (0024, CK-51a) --")
    # An index arrives with its reader: account_usage's WHERE names both
    # columns over every gathering (`keeper_account_id = :account OR
    # groups.keeper_account_id = :account`). Owed since 0023 (whose kickoff
    # was the re-run and the drop alone), re-homed past CK-50 ("no
    # migration"), landed at 0024. Named as the models' index=True names
    # them, so `alembic check` and this line agree. (`owning_group_id` was
    # left unindexed here on purpose — no writer, its reader looking the
    # group up by primary key — and gained its index at 0033, CK-76, with
    # its first readers BY the column; the block below.)
    for table, name in (
        ("gatherings", "ix_gatherings_keeper_account_id"),
        ("groups", "ix_groups_keeper_account_id"),
    ):
        shape = await index_shape(conn, name)
        ck.check(
            shape is not None and shape[0] == table and "(keeper_account_id)" in shape[1],
            f"index {name} exists on {table}.keeper_account_id",
            "index missing" if shape is None else f"found on {shape[0]!r}: {shape[1]}",
        )

    print("\n-- keeper shape integrity (CK-49a) --")
    # Guarded on the COLUMNS (the CK-43 lesson): at 0021 `gatherings`
    # exists and a query over the new columns is a crash, not a FAIL.
    if "gatherings" in tables and {"owning_group_id", "keeper_account_id"} <= set(
        columns["gatherings"]
    ):
        # The CHECK's own semantic, read back from the rows: no gathering
        # carries both a group and its own keeper. Structurally impossible
        # while the CHECK stands — the failing state is a database where
        # the constraint was dropped and a row written around it.
        double_kept = await scalar(
            conn,
            "SELECT count(*) FROM gatherings "
            "WHERE owning_group_id IS NOT NULL AND keeper_account_id IS NOT NULL",
        )
        ck.check(
            double_kept == 0,
            "no gathering carries both an owning group and its own keeper",
            f"{double_kept} gathering(s) with both columns set",
        )
        # NEVER ASSERTED, AND NOW UNREPRODUCIBLE: "every gathering's
        # keeper_account_id equals its old kept row's account." It was a
        # check run ONCE against the deploy in 0022's own verification
        # (WORKING-ON-NOW check (ff), 2026-09-18: nine rows, unanimous —
        # the CK-41 (dy) / CK-45 run-once precedent), frozen at nine the
        # moment CK-49b stopped writing the relation, and since 0023
        # dropped it there is nothing left to compare against. Nor "every
        # owning_group_id is NULL": true until CK-76 wrote the column, and
        # legitimately false since — the same precedent.
    else:
        ck.check(
            False,
            "keeper shape integrity",
            "gatherings table or its owning_group_id / keeper_account_id columns missing",
        )

    print("\n-- a gathering in a group (0033, CK-76) --")
    # The belongs-to link, written at last (decisions/2026-10-23-joining-a-
    # group-and-co-admins.md §4; the 2026-10-04 record §4, §9; the archive
    # record §6.1, §9): any member creates a gathering IN a household group,
    # `owning_group_id` set and the gathering's own keeper NULL (the CHECK
    # above), every other member invited by a person-targeted row at create
    # and a newcomer by rows at join. Three lines — the index and two
    # properties of the data.
    # (1) The index, by name, on its table and column (0033 — an index
    # arrives with its reader, and the column's first readers BY the column
    # are `GET /groups/{id}/gatherings` and the newcomer rows).
    owning_group_index = await index_shape(conn, "ix_gatherings_owning_group_id")
    ck.check(
        owning_group_index is not None
        and owning_group_index[0] == "gatherings"
        and "(owning_group_id)" in owning_group_index[1],
        "index ix_gatherings_owning_group_id exists on gatherings.owning_group_id",
        "index missing"
        if owning_group_index is None
        else f"found on {owning_group_index[0]!r}: {owning_group_index[1]}",
    )
    # Guarded on the tables and the column (the CK-43 lesson): below 0022
    # the column does not exist, and a query over it is a crash, not a FAIL.
    if {"gatherings", "groups", "gathering_invitations_pending"} <= tables and "owning_group_id" in set(
        columns["gatherings"]
    ):
        # (2) MEMBERS ONLY, AS DATA (record §9): a group's gathering reaches
        # the group's members by rows, so no pending (destination) invitation
        # may sit on a gathering that belongs to a group — the create route
        # refuses one with a 409 `members_only` before anything is written,
        # and this is the deployed backstop. The failing write is a
        # destination row written around the refusal.
        #
        # NARROWED AT 0037 (CK-92; the record §5): with a gathering's OUTSIDE
        # INVITATIONS on, the create writes pending rows on a group's
        # gathering, and turning them off revokes every LIVE one (neither
        # consumed nor revoked, an expired one included) in the transaction
        # that clears the setting — while a consumed or revoked row stays as
        # the history it is. So from 0037 the line reads: no LIVE pending row
        # on a group's gathering whose outside invitations are off. Below
        # 0037 the column does not exist and the old form stands, one line
        # either way.
        if "outside_invitations_since" in set(columns["gatherings"]):
            live_pending_while_off = await scalar(
                conn,
                "SELECT count(*) FROM gathering_invitations_pending p "
                "JOIN gatherings g ON g.id = p.gathering_id "
                "WHERE g.owning_group_id IS NOT NULL "
                "AND g.outside_invitations_since IS NULL "
                "AND p.consumed_at IS NULL AND p.revoked_at IS NULL",
            )
            ck.check(
                live_pending_while_off == 0,
                "no LIVE pending invitation (neither consumed nor revoked) sits on a group's gathering "
                "whose outside invitations are off",
                f"{live_pending_while_off} live pending invitation row(s) on a group gathering that is off",
            )
        else:
            pending_on_group_gathering = await scalar(
                conn,
                "SELECT count(*) FROM gathering_invitations_pending p "
                "JOIN gatherings g ON g.id = p.gathering_id "
                "WHERE g.owning_group_id IS NOT NULL",
            )
            ck.check(
                pending_on_group_gathering == 0,
                "no pending (destination) invitation sits on a gathering that belongs to a group",
                f"{pending_on_group_gathering} pending invitation row(s) on a group gathering",
            )
        # (3) EVERY GATHERING THAT BELONGS TO A GROUP BELONGS TO A HOUSEHOLD
        # GROUP (record §4: household groups only; the create route refuses
        # any other type with a field-level 422 at `group_id` — the rung-2
        # gate, consent-gate-defaults 2.0.0 §8's closing condition: no
        # gathering under a TEAM or CONGREGATION group ships before the home
        # group's default exists). Unreachable while every group is a
        # HOUSEHOLD; this line is what says so on every deployed row once
        # the other types arrive.
        non_household_group_gathering = await scalar(
            conn,
            "SELECT count(*) FROM gatherings g JOIN groups gr ON gr.id = g.owning_group_id "
            "WHERE gr.group_type <> 'HOUSEHOLD'",
        )
        ck.check(
            non_household_group_gathering == 0,
            "every gathering that belongs to a group belongs to a HOUSEHOLD group",
            f"{non_household_group_gathering} group gathering(s) under a non-HOUSEHOLD group",
        )
        # DELIBERATELY NOT ASSERTED: "every member of a group holds an
        # invitation to each of its upcoming gatherings." True from CK-76 to
        # CK-77 — every member's place was INVITED — and broken ON PURPOSE
        # since CK-77's shared-with and left-out places (the 2026-10-04
        # record §4), which are rows of another kind, or no row at all. Nor
        # its successor, "every live member holds a place of SOME kind on
        # each upcoming gathering": membership moves and rows never do, by
        # design (the archive record §6.1 — a member who joined after the
        # dates passed holds none, and the host may give them one), so a
        # line here would fail correctly on an ordinary database. The CK-41
        # (dy) / CK-45 run-once precedent.
    else:
        ck.check(
            False,
            "group gathering integrity",
            "gatherings / groups / gathering_invitations_pending or the owning_group_id column missing",
        )

    print("\n-- named CHECK constraints --")
    for name in (
        "ck_gatherings_memorial_decedent_name",
        "ck_gathering_invitations_exactly_one_target",
        "ck_gathering_invitations_pending_consumed_or_revoked",
        # CK-75 (0032): the group invitation's state machine, and the join
        # request's decided-means-both.
        "ck_group_invitations_pending_consumed_or_revoked",
        "ck_group_join_requests_decided_with_outcome",
    ):
        ck.check(name in check_constraints, f"CHECK {name} exists", "constraint missing")

    # --- Data integrity ----------------------------------------------------
    # This is the half that only means something against a database with rows:
    # 0008's accounts backfill had real people and organizations to act on only
    # in the Render dev database.
    print("\n-- accounts backfill integrity (0008) --")
    if {"people", "organizations", "accounts"} <= tables:
        people_count = await scalar(conn, "SELECT count(*) FROM people")
        org_count = await scalar(conn, "SELECT count(*) FROM organizations")
        account_count = await scalar(conn, "SELECT count(*) FROM accounts")

        orphan_people = await scalar(
            conn,
            "SELECT count(*) FROM people p LEFT JOIN accounts a ON a.id = p.account_id "
            "WHERE p.account_id IS NULL OR a.id IS NULL OR a.kind <> 'PERSON'",
        )
        ck.check(
            orphan_people == 0,
            "every person has an account of kind PERSON",
            f"{orphan_people} person row(s) with a missing, dangling, or wrong-kind account",
        )

        orphan_orgs = await scalar(
            conn,
            "SELECT count(*) FROM organizations o LEFT JOIN accounts a ON a.id = o.account_id "
            "WHERE o.account_id IS NULL OR a.id IS NULL OR a.kind <> 'ORGANIZATION'",
        )
        ck.check(
            orphan_orgs == 0,
            "every organization has an account of kind ORGANIZATION",
            f"{orphan_orgs} organization row(s) with a missing, dangling, or wrong-kind account",
        )

        ck.check(
            account_count == people_count + org_count,
            "accounts count == people + organizations (no orphans, no duplicates)",
            f"accounts={account_count}, people={people_count}, organizations={org_count}",
        )

        shared = await scalar(
            conn,
            "SELECT count(*) FROM (SELECT account_id FROM people "
            "GROUP BY account_id HAVING count(*) > 1) d",
        )
        ck.check(shared == 0, "no two people share an account_id", f"{shared} shared account_id(s)")
    else:
        ck.check(False, "accounts backfill integrity", "people/organizations/accounts missing")

    print("\n-- keeper invariant (0009; on the column since CK-49b, the relation gone at 0023) --")
    if "gatherings" in tables and "keeper_account_id" in set(columns["gatherings"]):
        # The load-bearing invariant in its only remaining form: a gathering
        # with its own keeper is never in grace — keep() clears the stamp in
        # the flush that writes the column; unkeep() and the deletion lapse
        # stamp in the statement that NULLs it. From 0009 to 0023 this read
        # "no kept gathering carries a stamp" through the relation, and
        # between CK-49b and 0023 it could fail legitimately (the relation
        # went stale). On the column it is exact — and it is also the
        # assertion that proves 0023's release guard held on the deploy: a
        # re-run without the guard would have written a keeper beside a stamp.
        breached = await scalar(
            conn,
            "SELECT count(*) FROM gatherings "
            "WHERE keeper_account_id IS NOT NULL AND last_keeper_left_at IS NOT NULL",
        )
        ck.check(
            breached == 0,
            "no gathering carries both its own keeper and a last_keeper_left_at stamp",
            f"{breached} gathering(s) both kept and in grace",
        )
    else:
        ck.check(False, "keeper invariant", "gatherings.keeper_account_id missing")

    print("\n-- occurrence text integrity (CK-20) --")
    if "occurrences" in tables:
        # NULL is the ONE representation of "no location / no map link" — the
        # API validators trim and reject blanks (CK-20), so an empty string
        # here means something wrote around them. Same class as the keeper
        # invariant above: vacuous while the columns hold no blanks, written
        # now because it is what will matter.
        blank_text = await scalar(
            conn,
            "SELECT count(*) FROM occurrences WHERE location = '' OR map_url = ''",
        )
        ck.check(
            blank_text == 0,
            "no occurrence stores an empty-string location or map_url",
            f"{blank_text} occurrence row(s) with an empty-string location or map_url",
        )
        # CK-21: map_url is rendered as a link href, so its scheme is
        # allowlisted to http/https by the API validator — any other scheme
        # here means something wrote around it, and a javascript: value is
        # script execution in a reader's browser. The accepted set literally
        # starts with http:// or https:// (the validator requires a netloc),
        # so the prefix match IS the scheme check for stored rows. Detail
        # prints the count only — a map link can identify a home, so the
        # value itself is never printed.
        bad_scheme = await scalar(
            conn,
            "SELECT count(*) FROM occurrences WHERE map_url IS NOT NULL "
            "AND map_url !~* '^https?://'",
        )
        ck.check(
            bad_scheme == 0,
            "no occurrence stores a map_url with a non-http(s) scheme",
            f"{bad_scheme} occurrence row(s) with a non-http(s) map_url scheme",
        )
    else:
        ck.check(False, "occurrence text integrity", "occurrences table missing")

    print("\n-- rsvp integrity (CK-27) --")
    if "rsvps" in tables:
        # Guest identity is a later phase: an account-holder RSVP (person_id
        # set) must never also carry guest_name/guest_email — a row that does
        # means something wrote around the router. Same class as the blank-
        # location check: vacuous until it isn't.
        ghost_guests = await scalar(
            conn,
            "SELECT count(*) FROM rsvps WHERE person_id IS NOT NULL "
            "AND (guest_name IS NOT NULL OR guest_email IS NOT NULL)",
        )
        ck.check(
            ghost_guests == 0,
            "no account-holder RSVP carries guest identity",
            f"{ghost_guests} rsvp row(s) with both a person and guest fields",
        )
        # stay_included modifies a "no" ("can't make it — keep me included");
        # the API refuses it with any other response, so a row like this means
        # something wrote around the validator. Interest data only — nothing
        # here (or anywhere) reads it for authorization.
        stray_flags = await scalar(
            conn,
            "SELECT count(*) FROM rsvps WHERE stay_included AND response <> 'no'",
        )
        ck.check(
            stray_flags == 0,
            "stay_included accompanies a 'no' response only",
            f"{stray_flags} rsvp row(s) with stay_included on a non-'no' response",
        )
    else:
        ck.check(False, "rsvp integrity", "rsvps table missing")

    print("\n-- companion integrity (CK-29) --")
    if "rsvp_companions" in tables:
        # NULL-shaped absence is "not in the list": the API trims and rejects
        # blanks (the CK-20 discipline), so a blank name here means something
        # wrote around it. Names are third-party personal data — the detail
        # prints the count only, never a value.
        blank_names = await scalar(
            conn,
            "SELECT count(*) FROM rsvp_companions WHERE btrim(name) = ''",
        )
        ck.check(
            blank_names == 0,
            "no companion row stores a blank name",
            f"{blank_names} companion row(s) with a blank name",
        )
        # The API caps the list at 10 per RSVP; more means something wrote
        # around the bound.
        over_bound = await scalar(
            conn,
            "SELECT count(*) FROM (SELECT rsvp_id FROM rsvp_companions "
            "GROUP BY rsvp_id HAVING count(*) > 10) o",
        )
        ck.check(
            over_bound == 0,
            "no RSVP holds more than 10 companions",
            f"{over_bound} RSVP(s) over the companion bound",
        )
        # Companions accompany a "yes" or "maybe" only — on a "no" they are
        # the noise the dropped head counts used to manufacture ("two people
        # are not coming with me"), refused at the API. stay_included's shape.
        on_a_no = await scalar(
            conn,
            "SELECT count(*) FROM rsvp_companions c JOIN rsvps r ON r.id = c.rsvp_id "
            "WHERE r.response = 'no'",
        )
        ck.check(
            on_a_no == 0,
            "no declined RSVP carries companions",
            f"{on_a_no} companion row(s) hanging off a 'no'",
        )
    else:
        ck.check(False, "companion integrity", "rsvp_companions table missing")

    print("\n-- media derivative integrity (CK-32) --")
    if {"media", "media_derivatives"} <= tables:
        # Publish is the last step and is atomic (pipeline record §8): the
        # worker writes the derivative rows in the same transaction that
        # moves the media row to `ready` (CK-36), so no derivative row ever
        # hangs off a photograph in any other rung. A row here means a
        # worker wrote around that — a half-published photograph. Detail
        # prints the count only.
        #
        # NARROWED AT CK-54, and the narrowing is the destruction ladder
        # rather than a relaxation. `destroying` is the ONE rung at which a
        # derivative row legitimately outlives `ready`: the API marks the
        # media row and decrements the counts, and the worker deletes the
        # objects and THEN the rows — delete-first, because a row claiming
        # `destroyed` over bytes still in the bucket is the promise this
        # routine exists to keep (services/ingest.py). So during a
        # destruction the rows are exactly the record of what is still
        # stored, which is what makes a stuck row legible to an operator.
        # The terminal half of the same fact is asserted below and is
        # STRICTER than this line ever was: a `destroyed` row has none.
        premature = await scalar(
            conn,
            "SELECT count(*) FROM media_derivatives d JOIN media m ON m.id = d.media_id "
            "WHERE m.status NOT IN ('ready', 'destroying')",
        )
        ck.check(
            premature == 0,
            "no derivative row hangs off a photograph that is neither ready nor being destroyed",
            f"{premature} derivative row(s) under a media row in no such rung",
        )
        # THE DESTRUCTION'S WHOLE POINT, as a property of the data (CK-54):
        # `destroyed` means the three published objects are gone, and the
        # derivative rows go in the same transaction that writes the rung.
        # A row here is a photograph the product has told someone was
        # destroyed while its layers are still described — and, since the
        # keys are derived from these rows, still in the bucket.
        undestroyed = await scalar(
            conn,
            "SELECT count(*) FROM media_derivatives d JOIN media m ON m.id = d.media_id "
            "WHERE m.status = 'destroyed'",
        )
        ck.check(
            undestroyed == 0,
            "no destroyed photograph still has derivative rows",
            f"{undestroyed} derivative row(s) under a destroyed media row",
        )
    else:
        ck.check(False, "media derivative integrity", "media/media_derivatives missing")

    print("\n-- a destroyed photograph's words (0040, CK-108) --")
    if {"media", "media_tags"} <= tables:
        # Since CK-108 the marking statement clears a photograph's file name
        # and caption and deletes its tags in the transaction that marks it
        # `destroying` (services/destruction.py::mark_for_destruction), and
        # 0040 did the same once for every row already marked or destroyed
        # (database-schema decision 56). So no row on either rung holds a
        # word a person wrote about it; a row here is a mark that went
        # around the one statement, or one the old instance made in the
        # deploy's window. Detail prints the count only, never a word.
        wordy = await scalar(
            conn,
            "SELECT count(*) FROM media m WHERE m.status IN ('destroying', 'destroyed') "
            "AND (m.filename IS NOT NULL OR m.caption IS NOT NULL "
            "OR EXISTS (SELECT 1 FROM media_tags t WHERE t.media_id = m.id))",
        )
        ck.check(
            wordy == 0,
            "no photograph being or been destroyed keeps a file name, a caption or a tag",
            f"{wordy} photograph(s) being or been destroyed still holding words",
        )
    else:
        ck.check(False, "a destroyed photograph's words", "media/media_tags missing")

    print("\n-- media publish integrity (CK-36) --")
    if {"media", "media_derivatives", "gatherings"} <= tables:
        # The publish transaction's three consequences on data, each a
        # property of whatever rows exist (never a count). Detail prints
        # counts only — a key is a function of a row id and is never
        # printed.
        # (1) A ready photograph has all three layers, one row each: the
        # transaction writes the three rows together or not at all, and a
        # ready row with fewer is a half-published photograph (or one
        # whose layers were deleted around the row).
        incomplete = await scalar(
            conn,
            "SELECT count(*) FROM media m WHERE m.status = 'ready' AND "
            "(SELECT count(DISTINCT d.layer) FROM media_derivatives d WHERE d.media_id = m.id) <> 3",
        )
        ck.check(
            incomplete == 0,
            "every ready photograph has exactly its three layers",
            f"{incomplete} ready media row(s) without all three derivative rows",
        )
        # (2) The storage class per layer (media-layers record §4):
        # archival on Infrequent Access, web and thumbnail on Standard,
        # spelled as R2 spells them. A row on the wrong class is a
        # photograph paying the wrong price — or being served from cold.
        misclassed = await scalar(
            conn,
            "SELECT count(*) FROM media_derivatives WHERE "
            "(layer = 'archival' AND storage_class <> 'STANDARD_IA') OR "
            "(layer <> 'archival' AND storage_class <> 'STANDARD')",
        )
        ck.check(
            misclassed == 0,
            "archival layers are on Infrequent Access; web and thumbnail on Standard",
            f"{misclassed} derivative row(s) on the wrong storage class",
        )
        # (3) gatherings.total_bytes is a maintained fact — the sum over
        # the derivative rows of the gathering's ready photographs, moved
        # in the transaction that writes those rows. A gathering whose
        # total disagrees with its rows had a publish land half-done, or
        # something moved total_bytes around the worker — either way the
        # quota is counting bytes that are not there, or missing bytes
        # that are.
        drifted = await scalar(
            conn,
            "SELECT count(*) FROM gatherings g WHERE g.total_bytes <> "
            "(SELECT coalesce(sum(d.size_bytes), 0) FROM media_derivatives d "
            " JOIN media m ON m.id = d.media_id "
            " WHERE m.gathering_id = g.id AND m.status = 'ready')",
        )
        ck.check(
            drifted == 0,
            "every gathering's total_bytes equals the sum over its ready photographs' layers",
            f"{drifted} gathering(s) whose total_bytes disagrees with its derivative rows",
        )
        # (4) gatherings.photo_count is the same fact counted rather than
        # summed (0024, CK-51a): the number of the gathering's `ready`
        # photographs - THE SAME RUNG as (3), deliberately, and incremented
        # in the SAME UPDATE statement as total_bytes, so (3) and (4) are one
        # fact checked twice. Publication state is not a term: a removed-
        # but-ready row holds its layers and its bytes and counts, and
        # neither column is decremented on removal.
        # BOTH ASSERTIONS SURVIVE CK-54 UNCHANGED, and that is the argument
        # its shape was chosen for: destruction decrements the two columns
        # in the one statement whose transaction also moves the row off
        # `ready`, so the row leaves the counted set and the expected sum
        # and count drop by exactly what was subtracted. A destruction
        # needs no new invariant, which means it has no new way to be
        # wrong. (The rows a `destroying` photograph still holds are
        # excluded here by the same `status = 'ready'` term.) A gathering whose count disagrees
        # with its rows had a publish land half-done, or something moved
        # one column without the other - which is exactly what a second
        # statement beside the one UPDATE would make possible. Guarded on
        # the column (the CK-43 lesson): at 0023 this is a crash, not a FAIL.
        if "photo_count" in set(columns["gatherings"]):
            miscounted = await scalar(
                conn,
                "SELECT count(*) FROM gatherings g WHERE g.photo_count <> "
                "(SELECT count(*) FROM media m WHERE m.gathering_id = g.id AND m.status = 'ready')",
            )
            ck.check(
                miscounted == 0,
                "every gathering's photo_count equals the count of its ready photographs",
                f"{miscounted} gathering(s) whose photo_count disagrees with its ready media rows",
            )
        else:
            ck.check(False, "photo_count integrity", "gatherings.photo_count missing")
    else:
        ck.check(False, "media publish integrity", "media/media_derivatives/gatherings missing")

    print("\n-- media publication integrity (CK-41) --")
    if "media" in tables:
        # A photograph cannot be published without derivatives: `live` is
        # written by the worker's publish transaction in the SAME statement
        # that moves the row to `ready` (and by migration 0019 over rows
        # that were already `ready`), so a `live` row in any other rung
        # means something wrote around the worker — a published photograph
        # nothing can serve. Real subjects since 0019, not a vacuous
        # quantification over an empty set. Detail prints the count only.
        #
        # NARROWED AT CK-55, and the narrowing is the destruction ladder
        # rather than a relaxation. Destruction (CK-54) retires the
        # rationale above BY DESIGN for two rungs: `destroy` leaves
        # `publication_state` alone — the bin record §7.2 keeps the emptied
        # row and its words for the audit trail, and `remove` is the act
        # that owns that column — and makes the row unreachable through
        # `status` instead, the one `status` term in `_visible_media`
        # (api/media.py), which every list, search and surface consults.
        # So a `live` row at `destroying` or `destroyed` is exactly what a
        # destruction is designed to leave, not a photograph something
        # wrote around the worker; CK-54's three real subjects read 189/1
        # on the deploy until this line admitted them. BOTH rungs, not the
        # terminal one alone: a `live` + `destroying` row is legitimate
        # for at least a worker cycle, and indefinitely if the destruction
        # dead-letters, so a line that failed inside that window would be
        # a false alarm by construction. NO NEW ASSERTION stands in for
        # what this line gave up — the difference from CK-54's narrowing
        # of the CK-32 line, where the terminal half had to be created —
        # because the excluded set already carries a STRICTER guarantee
        # than this line ever gave it: "no destroyed photograph still has
        # derivative rows" (the derivative-integrity section above). What
        # a `live` + `destroyed` row could hide — layers still described,
        # and so still in the bucket — is caught there.
        #
        # DELIBERATELY NOT ASSERTED: "no ready+pending row exists in a
        # gathering that resolves open." It is true the instant 0019 runs
        # and CK-44 can legitimately break it — CK-44 decided that a host
        # who turns review off later publishes nothing that waited, so this
        # stays unasserted. That check belonged to CK-41's deploy
        # verification (WORKING-ON-NOW check (dy)), run once, not to a
        # standing verifier.
        live_unready = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE publication_state = 'live' "
            "AND status NOT IN ('ready', 'destroying', 'destroyed')",
        )
        ck.check(
            live_unready == 0,
            "every live media row is ready or in the destruction ladder "
            "(nothing is published without its layers unless it is being destroyed)",
            f"{live_unready} live media row(s) in neither the ready rung nor the destruction ladder",
        )
    else:
        ck.check(False, "media publication integrity", "media table missing")

    print("\n-- media: the publication stamp (0020, CK-43) --")
    # WHO published a photograph, and WHEN (decisions/2026-09-13-the-hosts-
    # review.md §7). Both nullable, and NULL is meaningful on each:
    # `published_at` NULL means not (yet) published — or published before
    # 0020, which nothing backfills; `published_by_person_id` NULL means
    # THE RULE published it (the worker, where the gathering resolves
    # open) and no person did. A phase that "fixed" either to NOT NULL
    # would erase the distinction the columns exist to record.
    assert_columns(ck, columns, "media", nullable=("published_at", "published_by_person_id"))
    stamp_default = (
        await conn.execute(
            text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'media' "
                "AND column_name = 'published_at'"
            )
        )
    ).scalar()
    ck.check(
        stamp_default is None,
        "media.published_at has no server default (the publish writes it, or nothing does)",
        f"default is {stamp_default!r}",
    )
    # Provenance, never a subject: the publisher FK points at people with
    # NO delete rule — account deletion is anonymization, and the record
    # of who published stays attributed to the anonymized person (the
    # media_tags.added_by_person_id shape).
    publisher_fk = await fk_rule(conn, "fk_media_published_by_person_id")
    ck.check(
        publisher_fk is not None and publisher_fk[0] == "people",
        "media.published_by_person_id references people",
        f"found {publisher_fk!r}",
    )
    ck.check(
        publisher_fk is not None and publisher_fk[1] == "a",
        "media.published_by_person_id has no delete rule (provenance; nothing cascades from a person)",
        f"delete rule is {publisher_fk[1] if publisher_fk else None!r}",
    )

    print("\n-- media publication stamp integrity (CK-43) --")
    # Guarded on the COLUMNS, not just the table: `media` exists at 0019, and
    # an integrity query over a column that is not there is a crash, not a
    # FAIL (the temporary-downgrade negative test found this).
    if "media" in tables and {"published_at", "published_by_person_id"} <= set(columns["media"]):
        # (1) A person's act is always dated: a publisher with no
        # published_at means something wrote around both writers (the
        # host's publish stamps the pair together).
        undated_publisher = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE published_by_person_id IS NOT NULL AND published_at IS NULL",
        )
        ck.check(
            undated_publisher == 0,
            "every media row with a publisher carries a published_at",
            f"{undated_publisher} media row(s) with a publisher and no published_at",
        )
        # (2) A stamped row is never still `pending`: the stamp is written
        # in the same statement that leaves `pending` (to `live`), and a
        # row that later leaves `live` (a takedown, when built) keeps it.
        stamped_pending = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE published_at IS NOT NULL AND publication_state = 'pending'",
        )
        ck.check(
            stamped_pending == 0,
            "no pending media row carries a published_at",
            f"{stamped_pending} pending media row(s) carrying a published_at",
        )
        # DELIBERATELY NOT ASSERTED: "every live row has a published_at."
        # Its only truthful form is "...except the rows published before
        # 0020" (migration 0019's correction and CK-41's worker), and the
        # bound that scoping needs — the migration's instant — is recorded
        # nowhere; a created_at chosen by hand would be a magic number in a
        # verifier. Recorded as a fact instead: after 0020 every path that
        # writes `live` stamps it, so this number can only ever shrink — a
        # run that reads it LARGER than the last is the finding.
        unstamped_live = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE publication_state = 'live' AND published_at IS NULL",
        )
        ck.info("live media rows with no published_at (published before 0020; must never grow)", unstamped_live)
    else:
        ck.check(
            False,
            "media publication stamp integrity",
            "media table or its published_at / published_by_person_id columns missing",
        )

    print("\n-- media: who removed it (0026, CK-63) --")
    # WHO removed a photograph (decisions/2026-09-27-two-bins.md §3). There
    # are two bins and a photograph is in exactly one — the bin of whoever
    # removed it — and this column is the only fact that decides which:
    # the uploader's id puts the row in their own bin (they alone see it,
    # restore it, destroy it); anyone else's puts it in the gathering's
    # bin, which the uploader never sees again. Nullable, and NULL is
    # meaningful: NO RECORDED REMOVER — every row removed before 0026,
    # which nothing backfills, and which the read rule shows to nobody
    # rather than guess. The publication stamp's shape (0020): a person
    # FK with no delete rule, no default, never NOT NULL.
    assert_columns(ck, columns, "media", nullable=("removed_by_person_id",))
    remover_default = (
        await conn.execute(
            text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'media' "
                "AND column_name = 'removed_by_person_id'"
            )
        )
    ).scalar()
    ck.check(
        remover_default is None,
        "media.removed_by_person_id has no server default (remove and decline write it, or nothing does)",
        f"default is {remover_default!r}",
    )
    # Provenance, never a subject: the remover FK points at people with NO
    # delete rule — account deletion is anonymization, and the record of
    # who removed stays attributed to the anonymized person (the
    # published_by_person_id shape).
    remover_fk = await fk_rule(conn, "fk_media_removed_by_person_id")
    ck.check(
        remover_fk is not None and remover_fk[0] == "people",
        "media.removed_by_person_id references people",
        f"found {remover_fk!r}",
    )
    ck.check(
        remover_fk is not None and remover_fk[1] == "a",
        "media.removed_by_person_id has no delete rule (provenance; nothing cascades from a person)",
        f"delete rule is {remover_fk[1] if remover_fk else None!r}",
    )

    print("\n-- media removal attribution integrity (CK-63) --")
    # Guarded on the COLUMNS (the CK-43 lesson): a query over a column that
    # is not there is a crash, not a FAIL.
    if "media" in tables and {"removed_at", "removed_by_person_id"} <= set(columns["media"]):
        # (1) A remover is always dated: `remove` and `decline` write the
        # WHO and the WHEN in one statement, and `restore` clears both in
        # one statement, so a remover with no removed_at means something
        # wrote around all three. NULL remover with a removed_at is fine —
        # that is every row removed before 0026.
        undated_remover = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE removed_by_person_id IS NOT NULL AND removed_at IS NULL",
        )
        ck.check(
            undated_remover == 0,
            "every media row with a remover carries a removed_at",
            f"{undated_remover} media row(s) with a remover and no removed_at",
        )
        # (2) A row that is not in the bin has no remover: restore clears
        # it on the way to `live` or `pending`, and a row destroyed straight
        # from `live` never had one. A remover on a `live` or `pending` row
        # means a restore wrote around its own statement, or something
        # moved publication_state without clearing the removal columns. A
        # `destroyed`/`destroying` row that was in the bin KEEPS its
        # remover as provenance (two-bins §5) and is `removed` — not
        # caught here, by design.
        remover_outside_bin = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE removed_by_person_id IS NOT NULL "
            "AND publication_state IN ('live', 'pending')",
        )
        ck.check(
            remover_outside_bin == 0,
            "no live or pending media row carries a remover (restore clears it with removed_at)",
            f"{remover_outside_bin} live/pending media row(s) carrying a remover",
        )
        # Recorded as a fact, never a failure: the removed rows with no
        # recorded remover. Every one predates 0026 (nothing backfills,
        # and every writer since stamps the pair), so this number can only
        # ever shrink as the sweep takes them — a run that reads it LARGER
        # than the last is the finding. The two 2026-09-14 declines are
        # among them until 2026-10-14.
        unattributed = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE removed_at IS NOT NULL AND removed_by_person_id IS NULL",
        )
        ck.info("removed media rows with no recorded remover (removed before 0026; must never grow)", unattributed)
    else:
        ck.check(
            False,
            "media removal attribution integrity",
            "media table or its removed_at / removed_by_person_id columns missing",
        )

    print("\n-- gathering co-hosts (0027, CK-68) --")
    # THE RELATION BESIDE THE HOST (decisions/2026-09-03-co-hosts.md §1,
    # §4): one row per (gathering, account) — a co-host — keyed on the
    # ACCOUNT as `host_account_id` is, so `is_host` and `may_administer`
    # compare one spine; the composite PK is the uniqueness; the index on
    # account_id answers "what does this account co-host" (the deletion
    # leg's reader); three FKs with NO delete rule — nothing cascades from
    # an account or a gathering (decision 15), and the deletion leg DELETES
    # an anonymized account's rows explicitly while `added_by_account_id`
    # stays as provenance. No capability column, ever: one flag and a
    # reserved list, never a permission matrix. Every line here is the
    # 0027 shape read back from the catalog — the 0022 idiom.
    ck.check("gathering_co_hosts" in tables, "table gathering_co_hosts exists", "table missing")
    assert_columns(
        ck,
        columns,
        "gathering_co_hosts",
        not_null=("gathering_id", "account_id", "added_by_account_id", "created_at"),
    )
    co_host_pk = await pk_columns(conn, "pk_gathering_co_hosts")
    ck.check(
        co_host_pk == ["gathering_id", "account_id"],
        "gathering_co_hosts primary key is (gathering_id, account_id) — an account co-hosts a gathering once",
        f"found {co_host_pk!r}",
    )
    for column, target, conname in (
        ("gathering_id", "gatherings", "fk_gathering_co_hosts_gathering_id"),
        ("account_id", "accounts", "fk_gathering_co_hosts_account_id"),
        ("added_by_account_id", "accounts", "fk_gathering_co_hosts_added_by_account_id"),
    ):
        fk = await fk_rule(conn, conname)
        ck.check(
            fk is not None and fk[0] == target,
            f"gathering_co_hosts.{column} references {target}",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"gathering_co_hosts.{column} has no delete rule (nothing cascades from an account or a gathering)",
            f"delete rule is {fk[1] if fk else None!r}",
        )
    co_host_index = await index_shape(conn, "ix_gathering_co_hosts_account_id")
    ck.check(
        co_host_index is not None
        and co_host_index[0] == "gathering_co_hosts"
        and "(account_id)" in co_host_index[1],
        "index ix_gathering_co_hosts_account_id exists on gathering_co_hosts.account_id",
        "index missing" if co_host_index is None else f"found on {co_host_index[0]!r}: {co_host_index[1]}",
    )

    print("\n-- gathering co-host integrity (CK-68) --")
    # Guarded on the TABLES (the CK-43 lesson): at 0026 a query over the
    # relation is a crash, not a FAIL.
    if "gathering_co_hosts" in tables and "gatherings" in tables:
        # HOST AND CO-HOST ARE EXCLUSIVE: `POST /gatherings/{id}/co-hosts`
        # refuses the host (`is_host`, a 422), and a host is never listed
        # among their own co-hosts. The failing state is a row written
        # around the endpoint — or a host TRANSFER (no surface yet) that
        # did not clear the recipient's co-host row first, which is the
        # case this line will catch when that surface exists.
        host_as_co_host = await scalar(
            conn,
            "SELECT count(*) FROM gathering_co_hosts c "
            "JOIN gatherings g ON g.id = c.gathering_id "
            "WHERE g.host_account_id = c.account_id",
        )
        ck.check(
            host_as_co_host == 0,
            "no co-host row names its gathering's own host (host and co-host are exclusive)",
            f"{host_as_co_host} co-host row(s) naming the gathering's host",
        )
    else:
        ck.check(
            False,
            "gathering co-host integrity",
            "gathering_co_hosts or gatherings table missing",
        )

    print("\n-- the host's choice: member places, and invitees_chosen (0034, CK-77) --")
    # THE TWO PLACES THAT ARE NOT "INVITED" AS A SIBLING RELATION (the
    # 2026-10-04 record §4, §9, §10; the participation record §4): one row
    # per (gathering, person) — shared with, or left out — beside the
    # person-targeted `gathering_invitations` row that IS "invited", so no
    # check that admits an invitee learned a filter and a place row grants
    # nothing until a read path opts in. Keyed on the PERSON as the
    # invitation row is; the composite PK is the uniqueness on this table
    # (the cross-table half is the data line below); the index on person_id
    # answers "where does this person stand" (the list statement's and the
    # media audience's reader); three FKs with NO delete rule — nothing
    # cascades from a person or a gathering (decision 15), and a deleted
    # account's row stays and admits nobody. `set_by_person_id` nullable:
    # NULL when the group's rule placed a newcomer (the CK-43 publisher
    # shape). `updated_at` nullable: stamped when the place changes. Every
    # line is the 0034 shape read back from the catalog — the 0022 idiom.
    ck.check(
        "gathering_member_places" in tables, "table gathering_member_places exists", "table missing"
    )
    assert_columns(
        ck,
        columns,
        "gathering_member_places",
        not_null=("gathering_id", "person_id", "place", "created_at"),
        nullable=("set_by_person_id", "updated_at"),
    )
    place_pk = await pk_columns(conn, "pk_gathering_member_places")
    ck.check(
        place_pk == ["gathering_id", "person_id"],
        "gathering_member_places primary key is (gathering_id, person_id) — one place per person per gathering",
        f"found {place_pk!r}",
    )
    for column, target, conname in (
        ("gathering_id", "gatherings", "fk_gathering_member_places_gathering_id"),
        ("person_id", "people", "fk_gathering_member_places_person_id"),
        ("set_by_person_id", "people", "fk_gathering_member_places_set_by_person_id"),
    ):
        fk = await fk_rule(conn, conname)
        ck.check(
            fk is not None and fk[0] == target,
            f"gathering_member_places.{column} references {target}",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"gathering_member_places.{column} has no delete rule (nothing cascades from a person or a gathering)",
            f"delete rule is {fk[1] if fk else None!r}",
        )
    place_index = await index_shape(conn, "ix_gathering_member_places_person_id")
    ck.check(
        place_index is not None
        and place_index[0] == "gathering_member_places"
        and "(person_id)" in place_index[1],
        "index ix_gathering_member_places_person_id exists on gathering_member_places.person_id",
        "index missing" if place_index is None else f"found on {place_index[0]!r}: {place_index[1]}",
    )
    # The type's labels, read from pg_enum (autogenerate never diffs them):
    # exactly the two places that are not "invited" — invited is the
    # invitation row, and a label for it here would be the second
    # representation the sibling-relation shape exists to prevent.
    place_labels = await enum_labels(conn, "member_place")
    ck.check(
        place_labels == ["shared_with", "left_out"],
        "member_place carries exactly 'shared_with', 'left_out' (invited is the invitation row, never a label)",
        f"found {place_labels!r}",
    )
    # `invitees_chosen`: did the host choose? NOT NULL, boolean, DEFAULT
    # false — the server default is RIGHT here (every writer that does not
    # know about choosing means "the whole group"; the pre-deploy window's
    # instance included), unlike `requires_approval`'s (decision 33). Read
    # with .first() so a missing column FAILs rather than passing vacuously.
    assert_columns(ck, columns, "gatherings", not_null=("invitees_chosen",))
    chosen_shape = await column_type_and_default(conn, "gatherings", "invitees_chosen")
    ck.check(
        chosen_shape is not None and chosen_shape[0] == "boolean",
        "gatherings.invitees_chosen is boolean",
        "column missing" if chosen_shape is None else f"type is {chosen_shape[0]!r}",
    )
    ck.check(
        chosen_shape is not None and chosen_shape[1] == "false",
        "gatherings.invitees_chosen defaults to false (the whole group invited, until the host chooses)",
        "column missing" if chosen_shape is None else f"default is {chosen_shape[1]!r}",
    )
    # THE CHECK — a standalone gathering has no group to choose from.
    ck.check(
        "ck_gatherings_invitees_chosen_needs_group" in check_constraints,
        "CHECK ck_gatherings_invitees_chosen_needs_group exists",
        "constraint missing",
    )

    print("\n-- member place integrity (CK-77) --")
    # Guarded on the tables and the column (the CK-43 lesson): below 0034 a
    # query over the relation is a crash, not a FAIL.
    if {"gathering_member_places", "gathering_invitations", "gatherings"} <= tables and (
        "invitees_chosen" in set(columns["gatherings"])
    ):
        # (1) ONE PLACE PER PERSON PER GATHERING, ACROSS THE TWO TABLES: a
        # person never holds both an invitation row and a place row for one
        # gathering. The places route deletes one as it writes the other,
        # and the create path writes each member into exactly one; the
        # failing state is a row written around them — or a reader that
        # would have to invent which place wins.
        both_rows = await scalar(
            conn,
            "SELECT count(*) FROM gathering_member_places p "
            "JOIN gathering_invitations i "
            "  ON i.gathering_id = p.gathering_id AND i.person_id = p.person_id",
        )
        ck.check(
            both_rows == 0,
            "no person holds both an invitation row and a place row for one gathering (one place each)",
            f"{both_rows} person(s) with a row of each kind on one gathering",
        )
        # (2) A PLACE ROW ONLY ON A GATHERING THAT BELONGS TO A GROUP: the
        # places exist to choose among a group's members, and a standalone
        # gathering has none. The create path and the places route both
        # refuse the standalone case before writing.
        placeless_group = await scalar(
            conn,
            "SELECT count(*) FROM gathering_member_places p "
            "JOIN gatherings g ON g.id = p.gathering_id WHERE g.owning_group_id IS NULL",
        )
        ck.check(
            placeless_group == 0,
            "every member place row sits on a gathering that belongs to a group",
            f"{placeless_group} place row(s) on a standalone gathering",
        )
        # (3) The CHECK above, re-asserted as DATA (the 0031 pattern): no
        # standalone gathering says its host chose. If the constraint were
        # ever dropped the shape line fails and so does this one.
        chosen_without_group = await scalar(
            conn,
            "SELECT count(*) FROM gatherings WHERE invitees_chosen AND owning_group_id IS NULL",
        )
        ck.check(
            chosen_without_group == 0,
            "no standalone gathering carries invitees_chosen",
            f"{chosen_without_group} standalone gathering(s) marked chosen",
        )
        # DELIBERATELY NOT ASSERTED: "every live member of a group holds a
        # place on each of its upcoming gatherings." Membership moves and
        # rows never do, by design (the archive record §6.1): a member who
        # joined after a gathering's dates passed holds no row, and the host
        # may give them one. The CK-76 block above says the same of the
        # invitation-only form.
    else:
        ck.check(
            False,
            "member place integrity",
            "gathering_member_places / gathering_invitations / gatherings.invitees_chosen missing",
        )

    print("\n-- outside invitations (0037, CK-92) --")
    # INVITING PEOPLE OUTSIDE THE GROUP (the 2026-10-04 record §5, §6, §10):
    # a SETTING on a group's gathering — `outside_invitations_since` (when it
    # was turned on, NULL while off) and `outside_invitations_by_person_id`
    # (who turned it on, FK -> people with NO delete rule, the house habit),
    # both set or both NULL (the first CHECK) and only on a gathering that
    # belongs to a group (the second — a standalone gathering takes an
    # emailed invitation from anyone already); `from_outside` on every
    # invitation row — NOT NULL, boolean, DEFAULT false, because every
    # writer that does not know about outsiders (the group create, joining,
    # the places route, a standalone accept) writes a member's or a
    # standalone row — true on exactly the rows turning the setting off
    # removes; and `gathering_outside_alert_dismissals`, one row per
    # (gathering, person) who dismissed the line at the top, both FKs with
    # NO delete rule. Every line is the 0037 shape read back from the
    # catalog — the 0022 idiom.
    assert_columns(
        ck,
        columns,
        "gatherings",
        nullable=("outside_invitations_since", "outside_invitations_by_person_id"),
    )
    opener_fk = await fk_rule(conn, "fk_gatherings_outside_invitations_by_person_id")
    ck.check(
        opener_fk is not None and opener_fk[0] == "people",
        "gatherings.outside_invitations_by_person_id references people",
        f"found {opener_fk!r}",
    )
    ck.check(
        opener_fk is not None and opener_fk[1] == "a",
        "gatherings.outside_invitations_by_person_id has no delete rule (nothing cascades from a person)",
        f"delete rule is {opener_fk[1] if opener_fk else None!r}",
    )
    for conname in (
        "ck_gatherings_outside_invitations_both_or_neither",
        "ck_gatherings_outside_invitations_need_group",
    ):
        ck.check(conname in check_constraints, f"CHECK {conname} exists", "constraint missing")
    assert_columns(ck, columns, "gathering_invitations", not_null=("from_outside",))
    outside_shape = await column_type_and_default(conn, "gathering_invitations", "from_outside")
    ck.check(
        outside_shape is not None and outside_shape[0] == "boolean",
        "gathering_invitations.from_outside is boolean",
        "column missing" if outside_shape is None else f"type is {outside_shape[0]!r}",
    )
    ck.check(
        outside_shape is not None and outside_shape[1] == "false",
        "gathering_invitations.from_outside defaults to false (a member's row, unless an outsider accepts)",
        "column missing" if outside_shape is None else f"default is {outside_shape[1]!r}",
    )
    ck.check(
        "gathering_outside_alert_dismissals" in tables,
        "table gathering_outside_alert_dismissals exists",
        "table missing",
    )
    assert_columns(
        ck,
        columns,
        "gathering_outside_alert_dismissals",
        not_null=("gathering_id", "person_id", "dismissed_at"),
    )
    dismissal_pk = await pk_columns(conn, "pk_gathering_outside_alert_dismissals")
    ck.check(
        dismissal_pk == ["gathering_id", "person_id"],
        "gathering_outside_alert_dismissals primary key is (gathering_id, person_id) "
        "- one dismissal per person per gathering",
        f"found {dismissal_pk!r}",
    )
    for column, target, conname in (
        ("gathering_id", "gatherings", "fk_gathering_outside_alert_dismissals_gathering_id"),
        ("person_id", "people", "fk_gathering_outside_alert_dismissals_person_id"),
    ):
        fk = await fk_rule(conn, conname)
        ck.check(
            fk is not None and fk[0] == target,
            f"gathering_outside_alert_dismissals.{column} references {target}",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"gathering_outside_alert_dismissals.{column} has no delete rule "
            "(nothing cascades from a person or a gathering)",
            f"delete rule is {fk[1] if fk else None!r}",
        )

    print("\n-- outside invitation integrity (CK-92) --")
    # Guarded on the columns (the CK-43 lesson): below 0037 a query over them
    # is a crash, not a FAIL.
    if {"gathering_invitations", "gatherings", "memberships"} <= tables and (
        "from_outside" in set(columns["gathering_invitations"])
        and "outside_invitations_since" in set(columns["gatherings"])
    ):
        # (1) AN OUTSIDER IS THERE ONLY WHILE THE SETTING IS ON: turning it
        # off deletes every `from_outside` row in the transaction that clears
        # the setting, and an acceptance writes one only under the gathering's
        # row lock with the setting on. The failing state is an outsider's
        # row left behind — someone outside the group still reading a
        # gathering its organisers closed to them. (A standalone gathering
        # has no setting, so a `from_outside` row there fails this line too.)
        stranded = await scalar(
            conn,
            "SELECT count(*) FROM gathering_invitations i "
            "JOIN gatherings g ON g.id = i.gathering_id "
            "WHERE i.from_outside "
            "AND (g.owning_group_id IS NULL OR g.outside_invitations_since IS NULL)",
        )
        ck.check(
            stranded == 0,
            "every from_outside invitation row sits on a group's gathering whose outside invitations are on",
            f"{stranded} from_outside row(s) on a gathering that is off or standalone",
        )
        # (2) A MEMBER IS NEVER AN OUTSIDER: joining the group clears the flag
        # on every one of the person's rows on the group's gatherings, in the
        # admission's transaction, and an acceptance writes it false for a
        # member. The failing state is a member whom a turn-off would remove.
        # Read against membership as DATA, here and nowhere at read time: the
        # flag is a row, and the routes never compute it.
        member_outsiders = await scalar(
            conn,
            "SELECT count(*) FROM gathering_invitations i "
            "JOIN gatherings g ON g.id = i.gathering_id "
            "JOIN memberships m ON m.group_id = g.owning_group_id AND m.person_id = i.person_id "
            "WHERE i.from_outside",
        )
        ck.check(
            member_outsiders == 0,
            "no from_outside invitation row's person holds a membership of the gathering's group",
            f"{member_outsiders} from_outside row(s) held by a member of the group",
        )
    else:
        ck.check(
            False,
            "outside invitation integrity",
            "gathering_invitations.from_outside / gatherings.outside_invitations_since missing",
        )

    print("\n-- covers from photographs (0035, CK-83a) --")
    # A COVER IS A POINTER ON ITS SUBJECT, CLEARED — NEVER RESOLVED THROUGH
    # LIVENESS (the merge record §1.3): on each of `gatherings` and `groups`,
    # the photograph (`cover_media_id`, FK -> media), the cover's version
    # (`cover_set_at`) and who set it (`cover_set_by_person_id`, FK ->
    # people — provenance, in no body), all nullable, both FKs with NO
    # delete rule (the house habit), the three all set or all NULL (the
    # CHECK), and a PARTIAL index on the pointer for the clearing statement
    # (services/covers.py — `WHERE cover_media_id = :media_id` in every
    # removal and destruction). Every line is the 0035 shape read back from
    # the catalog — the 0022 idiom.
    for subject in ("gatherings", "groups"):
        assert_columns(
            ck,
            columns,
            subject,
            nullable=("cover_media_id", "cover_set_at", "cover_set_by_person_id"),
        )
        for column, target in (("cover_media_id", "media"), ("cover_set_by_person_id", "people")):
            fk = await fk_rule(conn, f"fk_{subject}_{column}")
            ck.check(
                fk is not None and fk[0] == target,
                f"{subject}.{column} references {target}",
                f"found {fk!r}",
            )
            ck.check(
                fk is not None and fk[1] == "a",
                f"{subject}.{column} has no delete rule",
                f"delete rule is {fk[1] if fk else None!r}",
            )
        set_at_shape = await column_type_and_default(conn, subject, "cover_set_at")
        ck.check(
            set_at_shape is not None and set_at_shape[0] == "timestamp with time zone",
            f"{subject}.cover_set_at is timestamptz",
            "column missing" if set_at_shape is None else f"type is {set_at_shape[0]!r}",
        )
        ck.check(
            f"ck_{subject}_cover_all_or_none" in check_constraints,
            f"CHECK ck_{subject}_cover_all_or_none exists (at most one cover source, set iff its version and setter are)",
            "constraint missing",
        )
        cover_index = await index_shape(conn, f"ix_{subject}_cover_media_id")
        ck.check(
            cover_index is not None
            and cover_index[0] == subject
            and "(cover_media_id)" in cover_index[1]
            and "WHERE (cover_media_id IS NOT NULL)" in cover_index[1],
            f"partial index ix_{subject}_cover_media_id exists on {subject}.cover_media_id "
            "WHERE cover_media_id IS NOT NULL",
            "index missing" if cover_index is None else f"found on {cover_index[0]!r}: {cover_index[1]}",
        )

    print("\n-- cover integrity (CK-83a) --")
    # Guarded on the columns (the CK-43 lesson): below 0035 a query over a
    # cover column is a crash, not a FAIL.
    cover_columns = {"cover_media_id", "cover_set_at", "cover_set_by_person_id"}
    if {"gatherings", "groups", "media"} <= tables and all(
        cover_columns <= set(columns.get(subject, {})) for subject in ("gatherings", "groups")
    ):
        # (1) EVERY GATHERING'S COVER IS ONE OF ITS OWN PUBLISHED PHOTOGRAPHS:
        # `ready` and `live`, and in that gathering. The set path refuses
        # anything else (`not_in_gathering`, `not_published`), and removal
        # and destruction clear the pointer in the transaction that stops
        # the photograph being published — so a cover on a removed, pending,
        # destroyed or foreign photograph is a writer that went around both,
        # and the URL route refuses to serve it.
        bad_gathering_covers = await scalar(
            conn,
            "SELECT count(*) FROM gatherings g JOIN media m ON m.id = g.cover_media_id "
            "WHERE m.status <> 'ready' OR m.publication_state <> 'live' OR m.gathering_id <> g.id",
        )
        ck.check(
            bad_gathering_covers == 0,
            "every gathering's cover is a ready, published photograph of that gathering",
            f"{bad_gathering_covers} gathering(s) whose cover is not",
        )
        # (2) EVERY GROUP'S COVER IS A PUBLISHED PHOTOGRAPH FROM ONE OF THE
        # GROUP'S OWN GATHERINGS (`owning_group_id`) — the record §2's
        # 2026-10-13 row as amended by §1.3. The same two writers keep it.
        bad_group_covers = await scalar(
            conn,
            "SELECT count(*) FROM groups gr JOIN media m ON m.id = gr.cover_media_id "
            "JOIN gatherings g ON g.id = m.gathering_id "
            "WHERE m.status <> 'ready' OR m.publication_state <> 'live' "
            "OR g.owning_group_id IS DISTINCT FROM gr.id",
        )
        ck.check(
            bad_group_covers == 0,
            "every group's cover is a ready, published photograph from one of that group's gatherings",
            f"{bad_group_covers} group(s) whose cover is not",
        )
        # (3) The CHECKs above, re-asserted as DATA (the 0031 pattern): if a
        # constraint were ever dropped its shape line fails and so does this.
        # WIDENED AT CK-83b with the CHECK (0036): a cover's source is a
        # photograph OR an uploaded cover image — at most one — and either
        # one is set iff its version and its setter are. Below 0036 the
        # second source is not there to read, and the 0035 form is asked.
        for subject in ("gatherings", "groups"):
            if "cover_image_id" in columns.get(subject, {}):
                half_covers = await scalar(
                    conn,
                    f"SELECT count(*) FROM {subject} "
                    "WHERE num_nonnulls(cover_media_id, cover_image_id) > 1 "
                    "OR num_nonnulls(cover_media_id, cover_image_id, cover_set_at, "
                    "cover_set_by_person_id) NOT IN (0, 3)",
                )
            else:
                half_covers = await scalar(
                    conn,
                    f"SELECT count(*) FROM {subject} "
                    "WHERE num_nonnulls(cover_media_id, cover_set_at, cover_set_by_person_id) NOT IN (0, 3)",
                )
            ck.check(
                half_covers == 0,
                f"no {subject} row carries part of a cover, or two sources "
                "(one source with its version and setter, or nothing)",
                f"{half_covers} {subject} row(s) with part of a cover or two sources",
            )
    else:
        ck.check(
            False,
            "cover integrity",
            "gatherings / groups cover columns or media missing",
        )

    print("\n-- uploaded covers (0036, CK-83b) --")
    # AN UPLOADED COVER IS A SIBLING OF A PHOTOGRAPH, NEVER A KIND OF ONE (the
    # merge record §1.3; the CK-77 Gotcha's sibling-relation rule): one
    # `cover_images` row per upload and its job — the media row's pattern —
    # with exactly one subject, the uploader as provenance (NOT NULL, no
    # delete rule — the cover outlives the uploader's account), the declared
    # type and size, the media ladder's own `status` enum with no default,
    # the job columns, the media failure enum, `superseded_at`, and the two
    # layers' facts (four columns, all or none). And on each subject the
    # second source, `cover_image_id`, with the 0035 CHECK widened to admit
    # it. Every line is the 0036 shape read back from the catalog.
    ck.check("cover_images" in tables, "table cover_images exists", "table missing")
    assert_columns(
        ck,
        columns,
        "cover_images",
        not_null=("id", "uploaded_by_person_id", "content_type", "size_bytes", "status", "attempts", "created_at"),
        nullable=(
            "gathering_id",
            "group_id",
            "available_at",
            "claimed_at",
            "last_error",
            "failure_reason",
            "superseded_at",
            "web_content_type",
            "web_size_bytes",
            "thumbnail_content_type",
            "thumbnail_size_bytes",
        ),
    )
    image_pk = await pk_columns(conn, "pk_cover_images")
    ck.check(image_pk == ["id"], "cover_images primary key is (id)", f"found {image_pk!r}")
    for column, target in (
        ("gathering_id", "gatherings"),
        ("group_id", "groups"),
        ("uploaded_by_person_id", "people"),
    ):
        fk = await fk_rule(conn, f"fk_cover_images_{column}")
        ck.check(
            fk is not None and fk[0] == target,
            f"cover_images.{column} references {target}",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"cover_images.{column} has no delete rule",
            f"delete rule is {fk[1] if fk else None!r}",
        )
    for column, typname, label in (
        ("status", "media_status", "the media ladder's own enum, no default (a writer states the rung)"),
        ("failure_reason", "media_failure_reason", "the media failure enum, no default"),
    ):
        typed = (
            await conn.execute(
                text(
                    "SELECT udt_name, column_default FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'cover_images' "
                    "AND column_name = :c"
                ),
                {"c": column},
            )
        ).first()
        ck.check(
            typed is not None and typed[0] == typname and typed[1] is None,
            f"cover_images.{column} is of type {typname} ({label})",
            f"found {typed!r}",
        )
    for constraint, meaning in (
        ("ck_cover_images_one_subject", "exactly one of gathering_id and group_id"),
        ("ck_cover_images_layers_all_or_none", "the two layers' four facts all set or all NULL"),
    ):
        ck.check(constraint in check_constraints, f"CHECK {constraint} exists ({meaning})", "constraint missing")
    for column in ("gathering_id", "group_id"):
        name = f"ix_cover_images_{column}"
        shape = await index_shape(conn, name)
        ck.check(
            shape is not None
            and shape[0] == "cover_images"
            and f"({column})" in shape[1]
            and f"WHERE ({column} IS NOT NULL)" in shape[1],
            f"partial index {name} exists on cover_images.{column} WHERE {column} IS NOT NULL "
            "(the supersede statement's reader)",
            "index missing" if shape is None else f"found on {shape[0]!r}: {shape[1]}",
        )
    for subject in ("gatherings", "groups"):
        assert_columns(ck, columns, subject, nullable=("cover_image_id",))
        fk = await fk_rule(conn, f"fk_{subject}_cover_image_id")
        ck.check(
            fk is not None and fk[0] == "cover_images",
            f"{subject}.cover_image_id references cover_images",
            f"found {fk!r}",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"{subject}.cover_image_id has no delete rule",
            f"delete rule is {fk[1] if fk else None!r}",
        )
        image_index = await index_shape(conn, f"ix_{subject}_cover_image_id")
        ck.check(
            image_index is not None
            and image_index[0] == subject
            and "(cover_image_id)" in image_index[1]
            and "WHERE (cover_image_id IS NOT NULL)" in image_index[1],
            f"partial index ix_{subject}_cover_image_id exists on {subject}.cover_image_id "
            "WHERE cover_image_id IS NOT NULL",
            "index missing" if image_index is None else f"found on {image_index[0]!r}: {image_index[1]}",
        )
        # The widened CHECK, read back by its definition: the 0035 form would
        # refuse every uploaded cover, and a name alone cannot tell them apart.
        definition = (
            await conn.execute(
                text(
                    "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                    "WHERE c.conname = :n AND c.contype = 'c'"
                ),
                {"n": f"ck_{subject}_cover_all_or_none"},
            )
        ).scalar_one_or_none()
        ck.check(
            definition is not None and "cover_image_id" in definition and "cover_media_id" in definition,
            f"CHECK ck_{subject}_cover_all_or_none admits the uploaded source (0036's widened form)",
            "constraint missing" if definition is None else f"found {definition}",
        )

    print("\n-- uploaded cover integrity (CK-83b) --")
    # Guarded on the table and the columns (the CK-43 lesson): below 0036 a
    # query over them is a crash, not a FAIL. Properties of whatever rows
    # exist — never a count of them; detail prints counts only.
    if "cover_images" in tables and all(
        "cover_image_id" in columns.get(subject, {}) for subject in ("gatherings", "groups")
    ):
        # (1)(2) EVERY UPLOADED COVER IS A READY COVER IMAGE OF ITS OWN
        # SUBJECT. The worker writes the pointer in the transaction that moves
        # the row to `ready`, holding the subject's lock; every later act
        # retires it and moves the pointer in the same transaction. A pointer
        # at any other rung, or at another subject's image, is a writer that
        # went around both — and the URL route refuses to serve it.
        bad_gathering_images = await scalar(
            conn,
            "SELECT count(*) FROM gatherings g JOIN cover_images ci ON ci.id = g.cover_image_id "
            "WHERE ci.status <> 'ready' OR ci.gathering_id IS DISTINCT FROM g.id",
        )
        ck.check(
            bad_gathering_images == 0,
            "every gathering's uploaded cover is a ready cover image of that gathering",
            f"{bad_gathering_images} gathering(s) whose uploaded cover is not",
        )
        bad_group_images = await scalar(
            conn,
            "SELECT count(*) FROM groups gr JOIN cover_images ci ON ci.id = gr.cover_image_id "
            "WHERE ci.status <> 'ready' OR ci.group_id IS DISTINCT FROM gr.id",
        )
        ck.check(
            bad_group_images == 0,
            "every group's uploaded cover is a ready cover image of that group",
            f"{bad_group_images} group(s) whose uploaded cover is not",
        )
        # (3) AND THE CONVERSE: EVERY READY COVER IMAGE IS ITS SUBJECT'S COVER.
        # A row leaves `ready` (retired) in the transaction that points its
        # subject elsewhere; a `ready` row nothing points at is a replaced
        # picture stored forever — the failure the latest-act rule exists to
        # prevent, and the one the subject's lock order guards.
        orphaned = await scalar(
            conn,
            "SELECT count(*) FROM cover_images ci WHERE ci.status = 'ready' AND NOT EXISTS ("
            "SELECT 1 FROM gatherings g WHERE g.cover_image_id = ci.id AND g.id = ci.gathering_id) "
            "AND NOT EXISTS (SELECT 1 FROM groups gr WHERE gr.cover_image_id = ci.id AND gr.id = ci.group_id)",
        )
        ck.check(
            orphaned == 0,
            "every ready cover image is its subject's cover (none replaced and still stored)",
            f"{orphaned} ready cover image(s) no subject points at",
        )
        # (4) The CHECK, re-asserted as data: exactly one subject.
        two_subjects = await scalar(
            conn, "SELECT count(*) FROM cover_images WHERE num_nonnulls(gathering_id, group_id) <> 1"
        )
        ck.check(
            two_subjects == 0,
            "every cover image names exactly one subject",
            f"{two_subjects} cover image(s) with two subjects or none",
        )
        # (5) A REASON IF AND ONLY IF `failed` — the media row's rule (CK-71):
        # every path that writes `failed` writes the reason in the same
        # guarded statement, and `failed` is terminal.
        reason_mismatch = await scalar(
            conn,
            "SELECT count(*) FROM cover_images WHERE (failure_reason IS NOT NULL) <> (status = 'failed')",
        )
        ck.check(
            reason_mismatch == 0,
            "every failed cover image says why, and no other cover image does",
            f"{reason_mismatch} cover image(s) whose failure_reason disagrees with status",
        )
        # (6) A dead-lettered upload carries its operator reason too.
        silent_failures = await scalar(
            conn,
            "SELECT count(*) FROM cover_images WHERE status = 'failed' "
            "AND (last_error IS NULL OR btrim(last_error) = '')",
        )
        ck.check(
            silent_failures == 0,
            "every failed cover image carries a last_error",
            f"{silent_failures} failed cover image(s) with no last_error",
        )
        # (7) `claimed_at` MEANS "A WORKER HOLDS THIS ROW", ON THIS LADDER AS
        # ON THE MEDIA LADDERS (the CK-56 Gotcha): always set on `processing`,
        # and set only on `processing` or `destroying` — a destruction is
        # claimed in place, so a held one carries the stamp and a fresh one
        # does not.
        claim_mismatch = await scalar(
            conn,
            "SELECT count(*) FROM cover_images "
            "WHERE (status = 'processing' AND claimed_at IS NULL) "
            "OR (claimed_at IS NOT NULL AND status NOT IN ('processing', 'destroying'))",
        )
        ck.check(
            claim_mismatch == 0,
            "claimed_at is always set on a processing cover image, "
            "and set only on a processing or destroying one",
            f"{claim_mismatch} cover image(s) whose claimed_at disagrees with status",
        )
        # (8) The destruction ladder's counterpart (the media line's CK-57
        # shape, constant-free): a spent or retrying destruction, not held,
        # says why. A fresh one (attempts 0) legitimately says nothing.
        silent_destructions = await scalar(
            conn,
            "SELECT count(*) FROM cover_images WHERE status = 'destroying' "
            "AND attempts > 0 AND claimed_at IS NULL "
            "AND (last_error IS NULL OR btrim(last_error) = '')",
        )
        ck.check(
            silent_destructions == 0,
            "every destroying cover image that has spent an attempt and is not held carries a last_error",
            f"{silent_destructions} destroying cover image(s) that spent an attempt, are not held, "
            "and carry no last_error",
        )
        # (9) A `ready` row has its layers' facts: the worker records them in
        # the statement that moves it to `ready`.
        factless = await scalar(
            conn,
            "SELECT count(*) FROM cover_images WHERE status = 'ready' "
            "AND num_nonnulls(web_content_type, web_size_bytes, thumbnail_content_type, "
            "thumbnail_size_bytes) <> 4",
        )
        ck.check(
            factless == 0,
            "every ready cover image carries its two layers' facts",
            f"{factless} ready cover image(s) without them",
        )
        # (10) ...and only a row that holds or owes objects carries them:
        # recorded at `ready`, kept while `destroying`, cleared at
        # `destroyed` — a tombstone carries no image.
        stray_facts = await scalar(
            conn,
            "SELECT count(*) FROM cover_images WHERE status NOT IN ('ready', 'destroying') "
            "AND num_nonnulls(web_content_type, web_size_bytes, thumbnail_content_type, "
            "thumbnail_size_bytes) > 0",
        )
        ck.check(
            stray_facts == 0,
            "no cover image outside ready or destroying carries layer facts",
            f"{stray_facts} cover image(s) with layer facts on another rung",
        )
        # (11) `superseded_at` ONLY ON A ROW THAT IS `processing` (flagged for
        # the worker), `destroying` or `destroyed` — a superseded upload never
        # becomes `ready`, never rests at `failed`, `uploaded` or
        # `pending_upload`, and is never the cover.
        stray_supersede = await scalar(
            conn,
            "SELECT count(*) FROM cover_images WHERE superseded_at IS NOT NULL "
            "AND status NOT IN ('processing', 'destroying', 'destroyed')",
        )
        ck.check(
            stray_supersede == 0,
            "superseded_at is only on a processing, destroying or destroyed cover image",
            f"{stray_supersede} cover image(s) superseded on another rung",
        )
    else:
        ck.check(
            False,
            "uploaded cover integrity",
            "cover_images or a subject's cover_image_id column missing",
        )

    print("\n-- media upload integrity (CK-34) --")
    if "media" in tables:
        # Properties of whatever rows exist — never a count (pending rows
        # are reaped opportunistically, the CK-24 rule). Detail prints the
        # count only; a media row names a person and a gathering, and no
        # column of it is ever printed.
        # (1) uploaded_at is set when and only when the row has left
        # pending_upload: the confirm step stamps it in the transaction that
        # moves the rung, and nothing else writes it (0017).
        stamp_mismatch = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE (status = 'pending_upload') <> (uploaded_at IS NULL)",
        )
        ck.check(
            stamp_mismatch == 0,
            "uploaded_at is set when and only when the row has left pending_upload",
            f"{stamp_mismatch} media row(s) whose uploaded_at disagrees with status",
        )
        # (2) Every upload declares a size the intent endpoint would have
        # accepted: positive and at most 25 MB (decimal — record §6.6). The
        # presigned PUT signs the same number, so a row outside the bound
        # was written around the endpoint.
        out_of_bounds = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE upload_size_bytes <= 0 OR upload_size_bytes > 25000000",
        )
        ck.check(
            out_of_bounds == 0,
            "every media row declares a size within (0, 25 MB]",
            f"{out_of_bounds} media row(s) outside the upload size bound",
        )
        # (3) Every upload declares an image type — video is refused at the
        # intent endpoint (record §6.4), explicitly, never accepted-then-
        # failed. A prefix match rather than the endpoint's exact allowlist:
        # widening the allowlist within images must not fail a deployed
        # verifier, but a video type must.
        non_image = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE upload_content_type NOT LIKE 'image/%'",
        )
        ck.check(
            non_image == 0,
            "every media row declares an image content type (video is refused at intent)",
            f"{non_image} media row(s) with a non-image content type",
        )
    else:
        ck.check(False, "media upload integrity", "media table missing")

    print("\n-- media job integrity (CK-35) --")
    if "media" in tables:
        # The worker's invariants over the job columns — two at CK-35, a
        # third at CK-57 — properties of whatever rows exist. Detail prints
        # the count only.
        # (1) claimed_at is the reclaim clock and means "a worker holds this
        # row". The claim service stamps it at claim and clears it with
        # every outcome (release, retry, dead-letter), so a disagreement
        # means something wrote around it — a stranded row the reclaim
        # timeout would rescue every fifteen minutes forever, or a
        # processing row nothing can reclaim.
        #
        # NARROWED AT CK-56, and the narrowing is the destruction ladder
        # rather than a relaxation. This was written as an iff on
        # `processing` when `processing` was the only claimed rung. CK-54
        # added a second ladder, and `_claim` stamps `claimed_at`
        # unconditionally across both (services/ingest.py) — a destroy job
        # is claimed IN PLACE, because `destroying` is both the queue and
        # the claim — so ANY `destroying` row fails the old form while a
        # worker holds it. Confirmed on the deploy by WORKING-ON-NOW check
        # (gj), which read 189/1 on this line; the window is ~543 ms per
        # row, which is why five earlier runs missed it, but a stalled
        # claim needs a live worker to clear it, so a worker dying
        # mid-destruction would fail this line indefinitely.
        #
        # It is NOT an iff on the second rung, so the narrowing keeps the
        # two implications separately rather than widening the equality:
        # `processing` still implies a stamp, but a `destroying` row
        # legitimately has none when it is freshly marked (the API marks
        # straight to the rung with the job columns reset) and when it has
        # dead-lettered (the ladder is spent and the stamp is cleared).
        # Everything the old line caught is still caught: a claim stamp
        # stranded on an `uploaded`, `ready`, `failed` or `destroyed` row,
        # and a `processing` row with no stamp.
        #
        # ASSERTED AT CK-57 — (3) below, the second ladder's counterpart to
        # (2). It was DECLINED at CK-56, and the block that follows is kept
        # as it stood so the next reader can see that the constant-free
        # criterion was once WRONG, and why, rather than re-derive the same
        # rejected form. What changed in between is one keyword in
        # services/ingest.py: `_release_misconfigured` now writes
        # ERROR_CREDENTIAL_REJECTED into last_error, so the released row the
        # criterion matched — `destroying`, attempts 1, no stamp, NO REASON
        # — is no longer a reachable state: a released row says why it is
        # waiting. That is the whole of what made the criterion valid, and
        # it is why (3) needs no bound: every path that leaves a
        # `destroying` row unheld with an attempt spent writes a reason
        # (the transient rung, the spent ladder, the abandonment at
        # reclaim, and since CK-57 the release), because last_error's
        # meaning was narrowed to make that true — "why this row is not
        # progressing right now" (services/ingest.py, THIRD CLASS;
        # models/media.py). The mirrored-bound form stays rejected for the
        # reason below. *(As it stood from CK-56 to CK-57:)*
        # DELIBERATELY NOT ASSERTED, and the omission is chosen rather than
        # overlooked: the second ladder's counterpart to (2) below — "a
        # destroying row that has given up says why". A spent destruction
        # never becomes `failed` (CK-54 refused that: it would claim the
        # wrong job failed and would make the row visible again), so it
        # stays at `destroying` with its last_error and (2) never sees it.
        # Both candidate criteria were rejected at CK-56. The constant-free
        # one — `attempts > 0 AND claimed_at IS NULL` — reads as stronger
        # and is not: `_release_misconfigured` settles only `status` and
        # `claimed_at` (services/ingest.py), so a row abandoned once and
        # then released on a rejected credential sits at `destroying`,
        # attempts 1, no stamp, no reason, three layers intact and
        # claimable — healthy, and matching. Mirroring
        # `ingest.MAX_ATTEMPTS` has no reachable violation today (every
        # path that reaches the bound writes a reason) and would fail
        # SILENTLY if the constant moved: lowered it goes vacuous while
        # reading as coverage, raised it fires on that released row. The
        # real question is a code one — whether `_release_misconfigured`
        # should write a neutral reason, or clear a stale one, so that a
        # destroying row's last_error means one thing — and once it is
        # settled the assertion writes itself without a bound. CK-57.
        claim_mismatch = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE (status = 'processing' AND claimed_at IS NULL) "
            "OR (claimed_at IS NOT NULL AND status NOT IN ('processing', 'destroying'))",
        )
        ck.check(
            claim_mismatch == 0,
            "claimed_at is always set on a processing row, "
            "and set only on a processing or destroying one",
            f"{claim_mismatch} media row(s) whose claimed_at disagrees with status",
        )
        # (2) A dead-lettered row says why: `failed` always carries a
        # last_error (operator terms — the outcome, never the file), because
        # a failure with no reason is one nobody can act on. Never printed.
        silent_failures = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE status = 'failed' "
            "AND (last_error IS NULL OR btrim(last_error) = '')",
        )
        ck.check(
            silent_failures == 0,
            "every failed media row carries a last_error",
            f"{silent_failures} failed media row(s) with no last_error",
        )
        # (3) The destruction ladder's counterpart (CK-57 — declined at
        # CK-56, see the block above (1)): a spent destruction never becomes
        # `failed`, so (2) never sees it; it stays at `destroying`, unheld,
        # with its attempts spent and its reason written. CONSTANT-FREE: no
        # MAX_ATTEMPTS mirrored in. `attempts > 0` because a fresh mark
        # legitimately has attempts 0 and no reason (the mark resets the
        # job columns); `claimed_at IS NULL` because a held row still shows
        # the reason it was waiting on before the claim, which may be
        # nothing. Everything else — the transient rung, the spent ladder,
        # the abandonment at reclaim, the release — writes a reason, and
        # the release writing one is what makes this line valid. Never
        # printed.
        silent_destructions = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE status = 'destroying' "
            "AND attempts > 0 AND claimed_at IS NULL "
            "AND (last_error IS NULL OR btrim(last_error) = '')",
        )
        ck.check(
            silent_destructions == 0,
            "every destroying row that has spent an attempt and is not held carries a last_error",
            f"{silent_destructions} destroying media row(s) that spent an attempt, "
            "are not held, and carry no last_error",
        )
    else:
        ck.check(False, "media job integrity", "media table missing")

    print("\n-- media: the failure reason (0028, CK-71) --")
    # WHY a photograph could not be kept, FOR THE PERSON (pipeline record
    # §6.5 as amended at CK-71) — four values that each name what the
    # uploader can do, written by the worker beside `last_error` at the
    # dead-letter and never derived from it at runtime. Nullable with no
    # default, and the type is the column's own enum: a missing column or a
    # wrong type FAILs (the `.first()` discipline), never passes vacuously.
    assert_columns(ck, columns, "media", nullable=("failure_reason",))
    reason_column = (
        await conn.execute(
            text(
                "SELECT udt_name, column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'media' "
                "AND column_name = 'failure_reason'"
            )
        )
    ).first()
    ck.check(
        reason_column is not None and reason_column[0] == "media_failure_reason",
        "media.failure_reason is of type media_failure_reason",
        f"found {reason_column!r}",
    )
    ck.check(
        reason_column is not None and reason_column[1] is None,
        "media.failure_reason has no server default (the dead-letter writes it, or nothing does)",
        f"default is {reason_column[1] if reason_column else None!r}",
    )
    failure_reason = await enum_labels(conn, "media_failure_reason")
    for label in ("too_large", "unreadable", "upload_incomplete", "interrupted"):
        ck.check(
            label in failure_reason, f"media_failure_reason carries {label!r}", "label missing"
        )

    print("\n-- media failure-reason integrity (CK-71) --")
    # Guarded on the column (the CK-43 lesson): a query over a column that
    # is not there is a crash, not a FAIL.
    if "media" in tables and "failure_reason" in columns["media"]:
        # THE INVARIANT: a reason IF AND ONLY IF the row is `failed`. Every
        # path that writes `failed` writes a reason in the same guarded
        # statement (services/ingest.py), `failed` is terminal so nothing
        # clears one, and no other rung ever carries one. Exact once 0028's
        # backfill has run: the backfill classifies every pre-0028 failed
        # row by the stable prefix of the text the code wrote, and a row it
        # could not classify is reported on the migration's INFO line and
        # fails HERE — the finding the deploy check reads, never a reason
        # to add a fifth value. A dead-letter written by the OLD worker in
        # the deploy window (before its new instance took over) would land
        # here too, and is classified by the same prefixes, by hand.
        reason_mismatch = await scalar(
            conn,
            "SELECT count(*) FROM media "
            "WHERE (failure_reason IS NOT NULL) <> (status = 'failed')",
        )
        ck.check(
            reason_mismatch == 0,
            "every failed media row says why, and no other row does",
            f"{reason_mismatch} media row(s) whose failure_reason disagrees with status",
        )
    else:
        ck.check(
            False,
            "media failure-reason integrity",
            "media table or its failure_reason column missing",
        )

    print("\n-- media: words on a photograph (0018, CK-39) --")
    # The uploader's file name and the person's caption are nullable text on
    # the photograph — NULL is the one representation of "no name" / "no
    # caption", and the rows written before 0018 read NULL forever (nothing
    # is backfilled). Tags are ROWS, in a table with two columns it must
    # never grow (asserted absent below).
    assert_columns(ck, columns, "media", nullable=("filename", "caption"))
    ck.check("media_tags" in tables, "table media_tags exists", "missing")
    assert_columns(
        ck,
        columns,
        "media_tags",
        not_null=("media_id", "tag", "added_by_person_id"),
        # NO `gathering_id`: a tag hangs off a media row, which hangs off a
        # gathering — a column here is a second representation of a fact
        # the join already answers (the CK-13 refcount defect). And NO
        # person id for a TAGGED person, nullable or otherwise: a free-text
        # tag is the uploader's claim about their own photograph; a person
        # tag is a claim about someone else, and it gets its own record and
        # its own table when decided — a nullable column here would smuggle
        # the feature in as a schema detail (added_by_person_id is
        # provenance — who wrote the words — and is asserted present above).
        absent=("gathering_id", "person_id", "tagged_person_id", "subject_person_id"),
    )
    tag_fk = await fk_rule(conn, "fk_media_tags_media_id")
    ck.check(
        tag_fk is not None and tag_fk[0] == "media",
        "media_tags.media_id references media",
        "FK missing or pointing elsewhere",
    )
    # A tag on a deleted photograph is an assertion with nothing behind it;
    # a takedown removes the words with the picture.
    ck.check(
        tag_fk is not None and tag_fk[1] == "c",
        "tag rows are deleted with their photograph (ON DELETE CASCADE)",
        f"delete rule is {tag_fk[1]!r}" if tag_fk else "FK missing",
    )
    ck.check(
        "uq_media_tags_media_id_tag" in unique_constraints,
        "UNIQUE uq_media_tags_media_id_tag exists (one photograph, one tag, once)",
        "constraint missing",
    )

    print("\n-- media words integrity (CK-39) --")
    if {"media", "media_tags"} <= tables:
        # Properties of whatever rows exist. Detail prints counts only — a
        # caption is free text on a photograph of a child, a file name is
        # the uploader's, and a tag is a word about a photograph; none is
        # ever printed.
        # (1) The API trims and refuses blanks (the CK-20 discipline), so a
        # blank here means something wrote around it — and "" would be a
        # second representation of "no name" / "no caption" beside NULL.
        blank_words = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE btrim(filename) = '' OR btrim(caption) = ''",
        )
        ck.check(
            blank_words == 0,
            "no media row stores a blank filename or caption",
            f"{blank_words} media row(s) with a blank filename or caption",
        )
        blank_tags = await scalar(conn, "SELECT count(*) FROM media_tags WHERE btrim(tag) = ''")
        ck.check(
            blank_tags == 0,
            "no tag row stores a blank tag",
            f"{blank_tags} tag row(s) with a blank tag",
        )
        # (2) Two tags differing only in case are ONE tag — the API refuses
        # the pair; the UNIQUE beneath it is exact-match only, so a
        # case-variant pair here means something wrote around the API.
        case_twins = await scalar(
            conn,
            "SELECT count(*) FROM (SELECT media_id, lower(tag) FROM media_tags "
            "GROUP BY media_id, lower(tag) HAVING count(*) > 1) t",
        )
        ck.check(
            case_twins == 0,
            "no photograph carries two tags that differ only in case",
            f"{case_twins} (photograph, tag) pair(s) duplicated under lower()",
        )
        # (3) The API caps the list at 20 per photograph; more means
        # something wrote around the bound.
        over_bound = await scalar(
            conn,
            "SELECT count(*) FROM (SELECT media_id FROM media_tags "
            "GROUP BY media_id HAVING count(*) > 20) o",
        )
        ck.check(
            over_bound == 0,
            "no photograph holds more than 20 tags",
            f"{over_bound} photograph(s) over the tag bound",
        )
    else:
        ck.check(False, "media words integrity", "media/media_tags missing")

    print("\n-- pending invitation integrity (CK-25; the group's since CK-75) --")
    if "group_invitations_pending" in tables:
        # The same property on the group table (0032): an EMAIL destination
        # stored normalized; a count only, never an address.
        group_unnormalized = await scalar(
            conn,
            "SELECT count(*) FROM group_invitations_pending "
            "WHERE channel = 'EMAIL' AND destination <> lower(btrim(destination))",
        )
        ck.check(
            group_unnormalized == 0,
            "every EMAIL group-invitation destination is stored normalized",
            f"{group_unnormalized} pending row(s) with an unnormalized destination",
        )
    else:
        ck.check(False, "group invitation integrity", "group_invitations_pending missing")
    if "gathering_invitations_pending" in tables:
        # An EMAIL destination is stored normalized (trimmed + lowercased) by
        # the API validator — a row that isn't means something wrote around
        # it. Not a row COUNT (this table is reaped opportunistically and a
        # count would flap on an idle DB — the CK-24 rule); a property of
        # whatever rows exist. Detail prints the count only: a destination is
        # a third party's address and is never printed.
        unnormalized = await scalar(
            conn,
            "SELECT count(*) FROM gathering_invitations_pending "
            "WHERE channel = 'EMAIL' AND destination <> lower(btrim(destination))",
        )
        ck.check(
            unnormalized == 0,
            "every EMAIL pending-invitation destination is stored normalized",
            f"{unnormalized} pending row(s) with an unnormalized destination",
        )
    else:
        ck.check(
            False, "pending invitation integrity", "gathering_invitations_pending missing"
        )

    print(
        "\n-- billing: the paid tiers' rows (0029, CK-73; cancel_at 0030, CK-73.1; "
        "the scheduled change 0031, CK-73.2) --"
    )
    # Two tables that connect an account to a payment provider (paid-tiers
    # record §9): the provider's customer id, and a local copy of the facts
    # the allowance is DERIVED from — the plan and the provider's status.
    # NO allowance column, NO is-paid boolean, nowhere (the never-stored
    # rule; asserted absent on both tables): the number is computed at read
    # time from plan and status (services/keeping.py), and a cached copy
    # would go stale the moment a card failed.
    ck.check("billing_customers" in tables, "table billing_customers exists", "missing")
    assert_columns(
        ck,
        columns,
        "billing_customers",
        not_null=("account_id", "provider", "provider_customer_id", "created_at"),
        absent=("allowance", "is_paid", "entitlement"),
    )
    ck.check("subscriptions" in tables, "table subscriptions exists", "missing")
    assert_columns(
        ck,
        columns,
        "subscriptions",
        not_null=(
            "id",
            "account_id",
            "provider",
            "provider_subscription_id",
            "plan",
            "status",
            "cancel_at_period_end",
            "created_at",
        ),
        nullable=("current_period_end", "cancel_at", "scheduled_plan", "scheduled_plan_at", "updated_at"),
        absent=("allowance", "is_paid", "entitlement", "next_allowance", "scheduled_allowance"),
    )
    # `status` is TEXT, never an enum: the provider's value verbatim, so a
    # status the provider adds is stored rather than refused; which values
    # are PAID is keeping.PAID_STATUSES's decision, not the schema's.
    status_column = await column_type_and_default(conn, "subscriptions", "status")
    ck.check(
        status_column is not None and status_column[0] == "text",
        "subscriptions.status is text (the provider's value verbatim, never an enum)",
        f"found {status_column!r}",
    )
    # `cancel_at` (0030, CK-73.1): WHEN the subscription is set to end —
    # Stripe's own field verbatim, as an instant. Under 2026-09-30.endive
    # the Customer Portal cancels by setting it and leaving
    # `cancel_at_period_end` false, so the boolean alone misses every
    # portal cancellation (CK-73's check (ir)). Nullable (the line above,
    # which FAILs on a missing column), timestamptz, no default: the
    # webhook writes it from a fetched subscription, or nothing does.
    # Read with `.first()`, so a missing column FAILs here too.
    cancel_at_column = await column_type_and_default(conn, "subscriptions", "cancel_at")
    ck.check(
        cancel_at_column is not None and cancel_at_column[0] == "timestamp with time zone",
        "subscriptions.cancel_at is timestamp with time zone",
        f"found {cancel_at_column!r}",
    )
    ck.check(
        cancel_at_column is not None and cancel_at_column[1] is None,
        "subscriptions.cancel_at has no server default (the webhook writes it, or nothing does)",
        f"default is {cancel_at_column[1] if cancel_at_column else None!r}",
    )
    # THE SCHEDULED CHANGE (0031, CK-73.2): a downgrade waiting for renewal
    # is a SUBSCRIPTION SCHEDULE at Stripe (the paid-tiers record §2's
    # portal bullet, §12 as amended), and the row stores two of its facts
    # verbatim — the plan of the schedule's NEXT phase and the instant it
    # starts — BOTH SET OR BOTH NULL (the CHECK below). The allowance never
    # reads them: a downgrade scheduled for renewal is still the higher
    # plan until Stripe changes the item. Nullable (the column loop above,
    # which FAILs on a missing column), the plan on the column's own enum
    # and the instant timestamptz, no default on either — the webhook
    # writes them from a fetched subscription, or nothing does. Each read
    # with `.first()`, so a missing column FAILs here too. No "next
    # allowance" column, asserted absent above: the surface's figure is
    # derived from the plan at read time.
    scheduled_plan_column = (
        await conn.execute(
            text(
                "SELECT udt_name, column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'subscriptions' "
                "AND column_name = 'scheduled_plan'"
            )
        )
    ).first()
    ck.check(
        scheduled_plan_column is not None and scheduled_plan_column[0] == "billing_plan",
        "subscriptions.scheduled_plan is of type billing_plan",
        f"found {scheduled_plan_column!r}",
    )
    ck.check(
        scheduled_plan_column is not None and scheduled_plan_column[1] is None,
        "subscriptions.scheduled_plan has no server default (the webhook writes it, or nothing does)",
        f"default is {scheduled_plan_column[1] if scheduled_plan_column else None!r}",
    )
    scheduled_at_column = await column_type_and_default(conn, "subscriptions", "scheduled_plan_at")
    ck.check(
        scheduled_at_column is not None and scheduled_at_column[0] == "timestamp with time zone",
        "subscriptions.scheduled_plan_at is timestamp with time zone",
        f"found {scheduled_at_column!r}",
    )
    ck.check(
        scheduled_at_column is not None and scheduled_at_column[1] is None,
        "subscriptions.scheduled_plan_at has no server default (the webhook writes it, or nothing does)",
        f"default is {scheduled_at_column[1] if scheduled_at_column else None!r}",
    )
    # A plan and an instant are ONE fact — a change — and half of one is a
    # row nothing wrote: the CHECK makes it structural, by name.
    ck.check(
        "ck_subscriptions_scheduled_plan_both_or_neither" in check_constraints,
        "CHECK ck_subscriptions_scheduled_plan_both_or_neither exists",
        "constraint missing",
    )
    # The two types and their labels — read from pg_enum, because
    # autogenerate never diffs enum labels.
    billing_provider = await enum_labels(conn, "billing_provider")
    ck.check("stripe" in billing_provider, "billing_provider carries 'stripe'", "label missing")
    billing_plan = await enum_labels(conn, "billing_plan")
    for label in ("photos_100k", "photos_300k"):
        ck.check(label in billing_plan, f"billing_plan carries {label!r}", "label missing")
    # The two plain uniques: a provider customer belongs to one account; a
    # provider subscription is one local row.
    for name in (
        "uq_billing_customers_provider_provider_customer_id",
        "uq_subscriptions_provider_provider_subscription_id",
    ):
        ck.check(name in unique_constraints, f"UNIQUE {name} exists", "constraint missing")
    # THE BACKSTOP: at most one subscription per account in a paid status —
    # a partial unique index whose predicate names the paid set literally
    # (keeping.PAID_STATUSES, pinned to agree by test). Read by name with
    # its definition (`.first()`, so a missing index FAILs).
    paid_unique = await index_shape(conn, "uq_subscriptions_account_id_paid")
    ck.check(
        paid_unique is not None and paid_unique[0] == "subscriptions",
        "partial UNIQUE uq_subscriptions_account_id_paid exists on subscriptions",
        f"found {paid_unique!r}",
    )
    ck.check(
        paid_unique is not None
        and "UNIQUE" in paid_unique[1]
        and "(account_id)" in paid_unique[1]
        and "WHERE" in paid_unique[1]
        and "'active'" in paid_unique[1]
        and "'past_due'" in paid_unique[1],
        "uq_subscriptions_account_id_paid is UNIQUE on (account_id) "
        "WHERE status IN ('active', 'past_due')",
        f"definition is {paid_unique[1] if paid_unique else None!r}",
    )
    account_index = await index_shape(conn, "ix_subscriptions_account_id")
    ck.check(
        account_index is not None and account_index[0] == "subscriptions",
        "index ix_subscriptions_account_id exists on subscriptions",
        f"found {account_index!r}",
    )
    # Both FKs target accounts with NO delete rule (decision 15): the
    # deletion leg deletes the rows explicitly, after closing the provider's
    # customer.
    for conname in ("fk_billing_customers_account_id", "fk_subscriptions_account_id"):
        fk = await fk_rule(conn, conname)
        ck.check(
            fk is not None and fk[0] == "accounts",
            f"{conname} references accounts",
            "FK missing or pointing elsewhere",
        )
        ck.check(
            fk is not None and fk[1] == "a",
            f"{conname} has no delete rule (nothing cascades from an account)",
            f"delete rule is {fk[1]!r}" if fk else "FK missing",
        )

    print("\n-- billing integrity (CK-73) --")
    # Guarded on both tables (the CK-43 lesson). Properties of whatever rows
    # exist; detail prints counts only — a customer id or a subscription id
    # is the provider's handle for a person's billing and is never printed.
    if {"billing_customers", "subscriptions"} <= tables:
        # (1) Every subscription's account holds the provider's customer: the
        # webhook keys the account THROUGH billing_customers (never through
        # metadata), so a subscription row with no customer row of the same
        # provider is one nothing could have written — or a customer row
        # deleted without its subscriptions.
        orphaned = await scalar(
            conn,
            "SELECT count(*) FROM subscriptions s WHERE NOT EXISTS ("
            "SELECT 1 FROM billing_customers c "
            "WHERE c.account_id = s.account_id AND c.provider = s.provider)",
        )
        ck.check(
            orphaned == 0,
            "every subscription's account has a billing_customers row of the same provider",
            f"{orphaned} subscription row(s) with no customer row for the account and provider",
        )
        # (2) No billing row on an anonymized account (through
        # people.account_id): deletion closes the provider's customer and
        # then deletes both rows in the anonymization transaction. A row
        # here means a deletion that was half-done — anonymized on our side
        # with a billing relationship still recorded.
        for table in ("billing_customers", "subscriptions"):
            on_deleted = await scalar(
                conn,
                f"SELECT count(*) FROM {table} b "
                "JOIN people p ON p.account_id = b.account_id "
                "WHERE p.anonymized_at IS NOT NULL",
            )
            ck.check(
                on_deleted == 0,
                f"no {table} row belongs to an anonymized account",
                f"{on_deleted} {table} row(s) on an anonymized account",
            )
        # (3) At most one subscription per account in a paid status — the
        # partial unique above, re-asserted as DATA: if the index were ever
        # dropped the shape line fails and so does this one.
        double_paid = await scalar(
            conn,
            "SELECT count(*) FROM (SELECT account_id FROM subscriptions "
            "WHERE status IN ('active', 'past_due') "
            "GROUP BY account_id HAVING count(*) > 1) d",
        )
        ck.check(
            double_paid == 0,
            "no account holds two subscriptions in a paid status",
            f"{double_paid} account(s) with more than one paid subscription",
        )
        # (4) The scheduled change's two columns are set together or not at
        # all (0031, CK-73.2) — the CHECK above, re-asserted as DATA: if the
        # constraint were ever dropped the shape line fails and so does this
        # one. Guarded on the columns (the CK-43 lesson): a query over a
        # column that is not there is a crash, not a FAIL.
        if {"scheduled_plan", "scheduled_plan_at"} <= set(columns["subscriptions"]):
            half_scheduled = await scalar(
                conn,
                "SELECT count(*) FROM subscriptions "
                "WHERE (scheduled_plan IS NULL) <> (scheduled_plan_at IS NULL)",
            )
            ck.check(
                half_scheduled == 0,
                "no subscription carries a scheduled plan without its instant, or an instant without its plan",
                f"{half_scheduled} subscription row(s) with half a scheduled change",
            )
        else:
            ck.check(
                False,
                "scheduled-change integrity",
                "subscriptions.scheduled_plan or subscriptions.scheduled_plan_at missing",
            )
    else:
        ck.check(False, "billing integrity", "billing_customers or subscriptions missing")

    print("\n-- the chat: posts' kind, the hold and the group's container (0038, CK-102) --")
    # THE SHAPE (the chat record §14; database-schema decision 54). A post
    # has a KIND since 0038 — a message, a join line or a setting line — and
    # a body exactly when it is a message (the two CHECKs), 1 to 4,000
    # characters. A removed post carries when and by whom (the third CHECK,
    # and the remover's FK with no delete rule: people rows are never
    # deleted). The date's FK sets NULL, closing 0016's recorded defect. The
    # reading index leads with gathering_id, so the single-column index went.
    assert_columns(
        ck,
        columns,
        "posts",
        not_null=("kind",),
        nullable=("body", "removed_by_person_id"),
    )
    post_kind = await enum_labels(conn, "post_kind")
    ck.check(
        post_kind
        == [
            "message",
            "joined",
            "outside_invitations_on",
            "outside_invitations_off",
            # 0045 (CK-116): a group's past messages opened or closed.
            "chat_history_opened",
            "chat_history_closed",
        ],
        "post_kind's labels are message, joined, outside_invitations_on, outside_invitations_off, "
        "chat_history_opened, chat_history_closed",
        f"found {post_kind!r}",
    )
    remover_fk = await fk_rule(conn, "fk_posts_removed_by_person_id")
    ck.check(
        remover_fk is not None and remover_fk[0] == "people",
        "posts.removed_by_person_id references people",
        f"found {remover_fk!r}",
    )
    ck.check(
        remover_fk is not None and remover_fk[1] == "a",
        "posts.removed_by_person_id has no delete rule (nothing cascades from a person)",
        f"found {remover_fk!r}",
    )
    date_fk = await fk_rule(conn, "fk_posts_occurrence_id")
    ck.check(
        date_fk is not None and date_fk[0] == "occurrences" and date_fk[1] == "n",
        "posts.occurrence_id's FK sets NULL when its date is deleted",
        f"found {date_fk!r}",
    )
    for name in ("ck_posts_body_iff_message", "ck_posts_body_length", "ck_posts_removed_iff_removed"):
        ck.check(name in check_constraints, f"CHECK {name} exists", "constraint missing")
    for name, shape in (
        ("ix_posts_gathering_id_created_at_id", "(gathering_id, created_at, id)"),
        ("ix_posts_author_person_id_created_at", "(author_person_id, created_at)"),
    ):
        index = await index_shape(conn, name)
        ck.check(
            index is not None and index[0] == "posts" and index[1].endswith(shape),
            f"index {name} is on posts {shape}",
            f"found {index!r}",
        )
    ck.check(
        await index_shape(conn, "ix_posts_gathering_id") is None,
        "the single-column ix_posts_gathering_id is gone (the reading index leads with gathering_id)",
        "index still present",
    )
    # The container's type. Added by `ADD VALUE` at 0038, so nothing in that
    # migration names it (the CK-71 Gotcha), and every comparison below with
    # it is `::text`: a database without the label reads zero, never fails.
    gathering_type = await enum_labels(conn, "gathering_type")
    ck.check("group_media" in gathering_type, "gathering_type carries 'group_media'", "label missing")

    # THE CONTAINER (the record's P1-P5): one per group, made by
    # services/group_chat.py's helper under the group's row lock, and holding
    # nothing but its group — no host, no date, no invitation or place row,
    # no co-host, no cover, no outside setting — so no way into a gathering
    # but the chat's ever opens on it. No index or CHECK can name the label,
    # so these lines are the backstop beside the lock.
    container = "gathering_type::text = 'group_media'"
    if {"gatherings", "occurrences", "gathering_invitations", "gathering_invitations_pending",
            "gathering_member_places", "gathering_co_hosts"} <= tables:
        orphaned = await scalar(
            conn, f"SELECT count(*) FROM gatherings WHERE {container} AND owning_group_id IS NULL"
        )
        ck.check(orphaned == 0, "every group_media gathering belongs to a group", f"{orphaned} without a group")
        doubled = await scalar(
            conn,
            f"SELECT count(*) FROM (SELECT owning_group_id FROM gatherings WHERE {container} "
            "AND owning_group_id IS NOT NULL GROUP BY owning_group_id HAVING count(*) > 1) d",
        )
        ck.check(doubled == 0, "no group holds more than one group_media gathering", f"{doubled} group(s) with two or more")
        hosted = await scalar(
            conn, f"SELECT count(*) FROM gatherings WHERE {container} AND host_account_id IS NOT NULL"
        )
        ck.check(hosted == 0, "no group_media gathering has a host", f"{hosted} with a host")
        dated = await scalar(
            conn,
            f"SELECT count(*) FROM gatherings g WHERE {container} "
            "AND EXISTS (SELECT 1 FROM occurrences o WHERE o.gathering_id = g.id)",
        )
        ck.check(dated == 0, "no group_media gathering has a date", f"{dated} with a date")
        with_rows = await scalar(
            conn,
            f"SELECT count(*) FROM gatherings g WHERE {container} AND ("
            "EXISTS (SELECT 1 FROM gathering_invitations i WHERE i.gathering_id = g.id) "
            "OR EXISTS (SELECT 1 FROM gathering_invitations_pending p WHERE p.gathering_id = g.id) "
            "OR EXISTS (SELECT 1 FROM gathering_member_places m WHERE m.gathering_id = g.id) "
            "OR EXISTS (SELECT 1 FROM gathering_co_hosts c WHERE c.gathering_id = g.id))",
        )
        ck.check(
            with_rows == 0,
            "no group_media gathering has an invitation, a pending invitation, a place row or a co-host",
            f"{with_rows} with one",
        )
        dressed = await scalar(
            conn,
            f"SELECT count(*) FROM gatherings WHERE {container} AND (cover_media_id IS NOT NULL "
            "OR cover_image_id IS NOT NULL OR outside_invitations_since IS NOT NULL)",
        )
        ck.check(dressed == 0, "no group_media gathering has a cover or an outside setting", f"{dressed} with one")
    else:
        ck.check(False, "group container integrity", "gatherings or a table hanging on it missing")

    # THE POSTS. An author and no guest name, no date, never pending, and a
    # removed one carries when and by whom — verifier lines, not CHECKs, so a
    # guest post or a reviewed one in a later phase needs no migration (P7).
    # A join line sits in its group's container; a setting line on a group's
    # gathering, never the container.
    posts_columns = columns.get("posts", {})
    if "posts" in tables and {"kind", "removed_by_person_id"} <= set(posts_columns):
        anonymous = await scalar(
            conn, "SELECT count(*) FROM posts WHERE author_person_id IS NULL OR guest_name IS NOT NULL"
        )
        ck.check(anonymous == 0, "every post has an author and no guest name", f"{anonymous} post(s) without")
        dated_posts = await scalar(conn, "SELECT count(*) FROM posts WHERE occurrence_id IS NOT NULL")
        ck.check(dated_posts == 0, "no post names a date", f"{dated_posts} post(s) naming one")
        waiting = await scalar(
            conn, "SELECT count(*) FROM posts WHERE publication_state::text NOT IN ('live', 'removed')"
        )
        ck.check(waiting == 0, "every post is live or removed, never pending", f"{waiting} post(s) otherwise")
        unheld = await scalar(
            conn,
            "SELECT count(*) FROM posts WHERE "
            "(publication_state::text = 'removed' AND (removed_at IS NULL OR removed_by_person_id IS NULL)) "
            "OR (publication_state::text <> 'removed' AND (removed_at IS NOT NULL OR removed_by_person_id IS NOT NULL))",
        )
        ck.check(
            unheld == 0,
            "every removed post carries when and by whom, and no live post does",
            f"{unheld} post(s) otherwise",
        )
        stray_joins = await scalar(
            conn,
            "SELECT count(*) FROM posts p WHERE p.kind::text = 'joined' AND NOT EXISTS ("
            "SELECT 1 FROM gatherings g WHERE g.id = p.gathering_id "
            "AND g.gathering_type::text = 'group_media' AND g.owning_group_id IS NOT NULL)",
        )
        ck.check(stray_joins == 0, "every join line sits in its group's container", f"{stray_joins} elsewhere")
        stray_settings = await scalar(
            conn,
            "SELECT count(*) FROM posts p WHERE p.kind::text IN ('outside_invitations_on', 'outside_invitations_off') "
            "AND NOT EXISTS (SELECT 1 FROM gatherings g WHERE g.id = p.gathering_id "
            "AND g.owning_group_id IS NOT NULL AND g.gathering_type::text <> 'group_media')",
        )
        ck.check(
            stray_settings == 0,
            "every setting line sits on a group's gathering, never the container",
            f"{stray_settings} elsewhere",
        )
    else:
        ck.check(False, "chat integrity", "posts.kind or posts.removed_by_person_id missing")

    # --- Reactions and reading positions (0039, CK-104) ----------------------
    print("\n-- the chat: reactions and how far each person has read (0039, CK-104) --")
    # SHAPE. The enum was made by CREATE TYPE, so its labels are its own; the
    # reaction's three columns are its key, its message's delete takes it, and
    # its person's never happens. A reading position is A PLACE AND NEVER A
    # TIME: four columns and no more, so a column saying when it moved fails
    # here, and no foreign key on the post - a held message is destroyed later
    # and the place it marked stays good.
    reaction_kind = await enum_labels(conn, "post_reaction_kind")
    seven = ["like", "heart", "laugh", "surprise", "sad", "thumbs_up", "celebrate"]
    ck.check(
        reaction_kind == seven,
        "post_reaction_kind's labels are like, heart, laugh, surprise, sad, thumbs_up, celebrate",
        f"found {reaction_kind!r}",
    )
    reaction_pk = await pk_columns(conn, "pk_post_reactions")
    ck.check(
        reaction_pk == ["post_id", "person_id", "kind"],
        "post_reactions is keyed on (post_id, person_id, kind)",
        f"found {reaction_pk!r}",
    )
    message_fk = await fk_rule(conn, "fk_post_reactions_post_id")
    ck.check(
        message_fk is not None and message_fk[0] == "posts" and message_fk[1] == "c",
        "post_reactions.post_id's FK cascades from posts (a message destroyed takes its reactions)",
        f"found {message_fk!r}",
    )
    reactor_fk = await fk_rule(conn, "fk_post_reactions_person_id")
    ck.check(
        reactor_fk is not None and reactor_fk[0] == "people" and reactor_fk[1] == "a",
        "post_reactions.person_id references people with no delete rule",
        f"found {reactor_fk!r}",
    )
    reactor_index = await index_shape(conn, "ix_post_reactions_person_id")
    ck.check(
        reactor_index is not None
        and reactor_index[0] == "post_reactions"
        and reactor_index[1].endswith("(person_id)"),
        "index ix_post_reactions_person_id is on post_reactions (person_id)",
        f"found {reactor_index!r}",
    )
    stamp = columns.get("posts", {}).get("reactions_updated_at")
    ck.check(stamp is True, "posts.reactions_updated_at is nullable", f"found nullable={stamp!r}")
    position_columns = columns.get("chat_read_positions", {})
    ck.check(
        position_columns
        == {"person_id": False, "gathering_id": False, "through_created_at": False, "through_post_id": False},
        "chat_read_positions holds person_id, gathering_id, through_created_at and through_post_id, "
        "each NOT NULL, and nothing else",
        f"found {position_columns!r}",
    )
    position_pk = await pk_columns(conn, "pk_chat_read_positions")
    ck.check(
        position_pk == ["person_id", "gathering_id"],
        "chat_read_positions is keyed on (person_id, gathering_id)",
        f"found {position_pk!r}",
    )
    position_fks = sorted(
        tuple(row)
        for row in (
            await conn.execute(
                text(
                    "SELECT c.confrelid::regclass::text, c.confdeltype::text FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "WHERE t.relname = 'chat_read_positions' AND c.contype = 'f'"
                )
            )
        ).all()
    )
    ck.check(
        position_fks == [("gatherings", "a"), ("people", "a")],
        "chat_read_positions references people and gatherings with no delete rule, and never a post",
        f"found {position_fks!r}",
    )

    # DATA. A reaction is one person's one sign on one message; a line the
    # chat wrote takes none, nor a held message; a deleted account leaves
    # none. A position is
    # held only by someone who can read its chat now: a group's container by
    # membership, a gathering by its host, a co-host or an invitation row -
    # every path that ends a person's reading deletes theirs in its own
    # transaction. A deleted account's memberships and invitations are KEPT,
    # so the two audience lines cannot see one it left behind: it has its
    # own. Every comparison is `::text` (the CK-71 Gotcha).
    if {
        "post_reactions",
        "chat_read_positions",
        "posts",
        "people",
        "gatherings",
        "memberships",
        "gathering_invitations",
        "gathering_co_hosts",
    } <= tables:
        doubled = await scalar(
            conn,
            "SELECT count(*) FROM (SELECT 1 FROM post_reactions "
            "GROUP BY post_id, person_id, kind HAVING count(*) > 1) d",
        )
        ck.check(doubled == 0, "one reaction of a kind per person per message", f"{doubled} doubled")
        named = ", ".join(f"'{kind}'" for kind in seven)
        strange = await scalar(conn, f"SELECT count(*) FROM post_reactions WHERE kind::text NOT IN ({named})")
        ck.check(strange == 0, "every reaction is one of the seven kinds", f"{strange} of another")
        on_lines = await scalar(
            conn,
            "SELECT count(*) FROM post_reactions r JOIN posts p ON p.id = r.post_id WHERE p.kind::text <> 'message'",
        )
        ck.check(on_lines == 0, "no reaction is on a line the chat wrote", f"{on_lines} on a line")
        # A removal takes the message's reactions in its own transaction (the
        # CK-104 fix-up), so a held message carries none.
        on_held = await scalar(
            conn,
            "SELECT count(*) FROM post_reactions r JOIN posts p ON p.id = r.post_id "
            "WHERE p.publication_state::text <> 'live'",
        )
        ck.check(on_held == 0, "no reaction is on a message that isn't live", f"{on_held} on a held message")
        left_behind = await scalar(
            conn,
            "SELECT count(*) FROM post_reactions r JOIN people p ON p.id = r.person_id "
            "WHERE p.anonymized_at IS NOT NULL",
        )
        ck.check(left_behind == 0, "no reaction is a deleted account's", f"{left_behind} left behind")
        outside_group = await scalar(
            conn,
            "SELECT count(*) FROM chat_read_positions c JOIN gatherings g ON g.id = c.gathering_id "
            "WHERE g.gathering_type::text = 'group_media' AND NOT EXISTS (SELECT 1 FROM memberships m "
            "WHERE m.group_id = g.owning_group_id AND m.person_id = c.person_id)",
        )
        ck.check(
            outside_group == 0,
            "no reading position is for a group's chat its person isn't in",
            f"{outside_group} position(s)",
        )
        outside_gathering = await scalar(
            conn,
            "SELECT count(*) FROM chat_read_positions c JOIN gatherings g ON g.id = c.gathering_id "
            "JOIN people p ON p.id = c.person_id WHERE g.gathering_type::text <> 'group_media' "
            "AND g.host_account_id IS DISTINCT FROM p.account_id "
            "AND NOT EXISTS (SELECT 1 FROM gathering_invitations i "
            "WHERE i.gathering_id = g.id AND i.person_id = p.id) "
            "AND NOT EXISTS (SELECT 1 FROM gathering_co_hosts h "
            "WHERE h.gathering_id = g.id AND h.account_id = p.account_id)",
        )
        ck.check(
            outside_gathering == 0,
            "no reading position is for a gathering's chat its person can't read",
            f"{outside_gathering} position(s)",
        )
        kept_places = await scalar(
            conn,
            "SELECT count(*) FROM chat_read_positions c JOIN people p ON p.id = c.person_id "
            "WHERE p.anonymized_at IS NOT NULL",
        )
        ck.check(kept_places == 0, "no reading position is a deleted account's", f"{kept_places} left behind")
    else:
        ck.check(False, "reactions and reading positions integrity", "a table is missing")

    # --- Deletion links (CK-109, 0041) ---------------------------------------
    # One asked-for deletion: a person's id, a token's hash and three times.
    # No address, no IP, no session (database-schema decision 57).
    print("\n-- deletion links (CK-109, 0041) --")
    link_columns = columns.get("account_deletion_requests", {})
    ck.check(
        link_columns
        == {
            "id": False,
            "person_id": False,
            "token_hash": False,
            "expires_at": False,
            "consumed_at": True,
            "created_at": False,
        },
        "account_deletion_requests holds id, person_id, token_hash, expires_at, consumed_at (nullable) "
        "and created_at, and nothing else",
        f"found {link_columns!r}",
    )
    link_fks = sorted(
        tuple(row)
        for row in (
            await conn.execute(
                text(
                    "SELECT c.confrelid::regclass::text, c.confdeltype::text FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "WHERE t.relname = 'account_deletion_requests' AND c.contype = 'f'"
                )
            )
        ).all()
    )
    ck.check(
        link_fks == [("people", "a")],
        "account_deletion_requests references people alone, with no delete rule",
        f"found {link_fks!r}",
    )
    link_index = await index_shape(conn, "ix_account_deletion_requests_person_id")
    ck.check(
        link_index is not None
        and link_index[0] == "account_deletion_requests"
        and link_index[1].endswith("(person_id)"),
        "index ix_account_deletion_requests_person_id is on account_deletion_requests (person_id)",
        f"found {link_index!r}",
    )
    link_unique = await index_shape(conn, "uq_account_deletion_requests_token_hash")
    ck.check(
        link_unique is not None
        and link_unique[0] == "account_deletion_requests"
        and "UNIQUE" in link_unique[1]
        and link_unique[1].endswith("(token_hash)"),
        "account_deletion_requests.token_hash is unique",
        f"found {link_unique!r}",
    )

    # DATA. A link is spent exactly when its person is deleted: the deletion
    # consumes one link and deletes every other of the person's, run out or
    # not, in its one transaction, and nothing else consumes one.
    if {"account_deletion_requests", "people"} <= tables:
        waiting = await scalar(
            conn,
            "SELECT count(*) FROM account_deletion_requests r JOIN people p ON p.id = r.person_id "
            "WHERE p.anonymized_at IS NOT NULL AND r.consumed_at IS NULL",
        )
        ck.check(waiting == 0, "no deletion link waits for a deleted account", f"{waiting} waiting")
        spent = await scalar(
            conn,
            "SELECT count(*) FROM account_deletion_requests r JOIN people p ON p.id = r.person_id "
            "WHERE p.anonymized_at IS NULL AND r.consumed_at IS NOT NULL",
        )
        ck.check(spent == 0, "no deletion link is spent for a live account", f"{spent} spent")
    else:
        ck.check(False, "no deletion link waits for a deleted account", "a table is missing")
        ck.check(False, "no deletion link is spent for a live account", "a table is missing")

    # --- The first account's invitation, and a link's sign-up (CK-111, 0042)
    # One address the operator typed and three times: no inviter, no IP, no
    # token (database-schema decision 58). And the id of the group link that
    # admitted a new address on its sign-in record, never the token
    # (decision 59).
    print("\n-- the first account's invitation and a link's sign-up (CK-111, 0042) --")
    invitation_columns = columns.get("account_invitations", {})
    ck.check(
        invitation_columns
        == {
            "id": False,
            "destination": False,
            "expires_at": False,
            "consumed_at": True,
            "created_at": False,
        },
        "account_invitations holds id, destination, expires_at, consumed_at (nullable) and created_at, "
        "and nothing else",
        f"found {invitation_columns!r}",
    )
    invitation_fks = (
        await conn.execute(
            text(
                "SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname = 'account_invitations' AND c.contype = 'f'"
            )
        )
    ).scalar()
    ck.check(
        invitation_fks == 0 and bool(invitation_columns),
        "account_invitations references nothing",
        f"found {invitation_fks} foreign key(s)",
    )
    token_columns = columns.get("magic_link_tokens", {})
    ck.check(
        token_columns.get("group_link_id") is True,
        "magic_link_tokens.group_link_id is nullable",
        f"found {token_columns.get('group_link_id')!r}",
    )
    group_link_fks = sorted(
        tuple(row)
        for row in (
            await conn.execute(
                text(
                    "SELECT c.confrelid::regclass::text, c.confdeltype::text FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey) "
                    "WHERE t.relname = 'magic_link_tokens' AND c.contype = 'f' "
                    "AND a.attname = 'group_link_id'"
                )
            )
        ).all()
    )
    ck.check(
        group_link_fks == [("group_links", "n")],
        "magic_link_tokens.group_link_id references group_links, ON DELETE SET NULL",
        f"found {group_link_fks!r}",
    )
    group_link_index = await index_shape(conn, "ix_magic_link_tokens_group_link_id")
    ck.check(
        group_link_index is not None
        and group_link_index[0] == "magic_link_tokens"
        and group_link_index[1].endswith("(group_link_id)"),
        "index ix_magic_link_tokens_group_link_id is on magic_link_tokens (group_link_id)",
        f"found {group_link_index!r}",
    )

    # DATA. The address is stored as sign-in normalizes it; an invitation is
    # spent only by the verify that makes its person, inside its week; and
    # none still waits once its address holds an account.
    if {"account_invitations", "people"} <= tables:
        shouty = await scalar(
            conn,
            "SELECT count(*) FROM account_invitations WHERE destination <> lower(btrim(destination))",
        )
        ck.check(shouty == 0, "every account invitation's address is normalized", f"{shouty} not")
        odd = await scalar(
            conn,
            "SELECT count(*) FROM account_invitations WHERE consumed_at IS NOT NULL "
            "AND (consumed_at < created_at OR consumed_at >= expires_at)",
        )
        ck.check(
            odd == 0,
            "a spent account invitation was spent between its making and its running out",
            f"{odd} outside",
        )
        waiting = await scalar(
            conn,
            "SELECT count(*) FROM account_invitations i JOIN people p ON p.email = i.destination "
            "WHERE p.anonymized_at IS NULL AND i.consumed_at IS NULL AND i.expires_at > now()",
        )
        ck.check(
            waiting == 0,
            "no account invitation waits for an address that already holds an account",
            f"{waiting} waiting",
        )
    else:
        ck.check(False, "every account invitation's address is normalized", "a table is missing")
        ck.check(
            False,
            "a spent account invitation was spent between its making and its running out",
            "a table is missing",
        )
        ck.check(
            False,
            "no account invitation waits for an address that already holds an account",
            "a table is missing",
        )

    # --- The photo backup (CK-114, 0043) -------------------------------------
    # When a photo's backup was written: a copy of its print-size layer in the
    # private bucket the worker alone reaches (database-schema decision 60).
    # Set by the worker's `ready` statement, or by the backup pass for a photo
    # ready before 0043; cleared by the statement that makes a row
    # `destroyed`. Nullable with no default and nothing backfilled: NULL on a
    # ready row is "waiting for the backup pass", counted below and never a
    # failure.
    print("\n-- media: the photo backup (CK-114, 0043) --")
    assert_columns(ck, columns, "media", nullable=("backed_up_at",))
    stamp_column = await column_type_and_default(conn, "media", "backed_up_at")
    ck.check(
        stamp_column is not None and stamp_column[0] == "timestamp with time zone",
        "media.backed_up_at is a timestamp with time zone",
        f"found {stamp_column!r}",
    )
    ck.check(
        stamp_column is not None and stamp_column[1] is None,
        "media.backed_up_at has no server default (the worker writes it, or nothing does)",
        f"default is {stamp_column[1] if stamp_column else None!r}",
    )
    if "media" in tables and "backed_up_at" in columns.get("media", {}):
        # A stamp only where a copy can exist: a ready photo, or one on its
        # way to destruction (the mark leaves the stamp; the routine deletes
        # the copy, then clears it at `destroyed`). Never a failed, an
        # in-flight or a destroyed row. Compared as text (the CK-71 rule).
        misplaced = await scalar(
            conn,
            "SELECT count(*) FROM media WHERE backed_up_at IS NOT NULL "
            "AND status::text NOT IN ('ready', 'destroying')",
        )
        ck.check(
            misplaced == 0,
            "only a ready or destroying photo carries a backup stamp; a destroyed photo carries none",
            f"{misplaced} row(s) stamped in another rung",
        )
        early = await scalar(
            conn, "SELECT count(*) FROM media WHERE backed_up_at IS NOT NULL AND backed_up_at < created_at"
        )
        ck.check(early == 0, "no photo was backed up before it was made", f"{early} row(s)")
        ck.info(
            "ready photos waiting for the backup pass (informational, not an assertion)",
            await scalar(
                conn, "SELECT count(*) FROM media WHERE status::text = 'ready' AND backed_up_at IS NULL"
            ),
        )
    else:
        ck.check(
            False,
            "only a ready or destroying photo carries a backup stamp; a destroyed photo carries none",
            "media table or its backed_up_at column missing",
        )
        ck.check(False, "no photo was backed up before it was made", "media table or its backed_up_at column missing")

    # --- The sign-in code (CK-115, 0044) -------------------------------------
    # A 6-digit code beside every sign-in link, on the link's own record
    # (database-schema decision 61): a keyed hash of it, never the code, and
    # the tries taken at it. A record made before 0044 has neither.
    print("\n-- magic_link_tokens: the sign-in code (CK-115, 0044) --")
    assert_columns(ck, columns, "magic_link_tokens", nullable=("code_hash",), not_null=("code_attempts",))
    hash_column = await column_type_and_default(conn, "magic_link_tokens", "code_hash")
    ck.check(
        hash_column == ("text", None),
        "magic_link_tokens.code_hash is text with no server default",
        f"found {hash_column!r}",
    )
    tries_column = await column_type_and_default(conn, "magic_link_tokens", "code_attempts")
    ck.check(
        tries_column == ("integer", "0"),
        "magic_link_tokens.code_attempts is an integer with server default 0",
        f"found {tries_column!r}",
    )
    hashed = "every sign-in code is stored as a 64-character hash, never as a code"
    tried = "no sign-in record holds fewer than 0 or more than 5 tries at its code"
    codeless = "no tries are counted on a sign-in record that has no code"
    if {"code_hash", "code_attempts"} <= set(columns.get("magic_link_tokens", {})):
        for label, wrong in (
            (hashed, "code_hash IS NOT NULL AND code_hash !~ '^[0-9a-f]{64}$'"),
            (tried, "code_attempts NOT BETWEEN 0 AND 5"),
            (codeless, "code_hash IS NULL AND code_attempts <> 0"),
        ):
            count = await scalar(conn, f"SELECT count(*) FROM magic_link_tokens WHERE {wrong}")
            ck.check(count == 0, label, f"{count} row(s)")
    else:
        for label in (hashed, tried, codeless):
            ck.check(False, label, "magic_link_tokens table or its code columns missing")

    # --- A group's past messages (CK-116, 0045) -------------------------------
    # Open or closed on the group's own row (database-schema decision 62): when
    # it was opened and by whom, both or neither, NULL the default. Each change
    # writes one line in the group's chat in the setting's transaction, so the
    # newest line about it and the row can never disagree.
    print("\n-- groups: past messages (CK-116, 0045) --")
    assert_columns(
        ck,
        columns,
        "groups",
        nullable=("chat_history_opened_at", "chat_history_opened_by_person_id"),
    )
    opened_fk = await fk_rule(conn, "fk_groups_chat_history_opened_by_person_id")
    ck.check(
        opened_fk is not None and opened_fk[0] == "people",
        "groups.chat_history_opened_by_person_id references people",
        f"found {opened_fk!r}",
    )
    ck.check(
        opened_fk is not None and opened_fk[1] == "a",
        "groups.chat_history_opened_by_person_id has no delete rule (nothing cascades from a person)",
        f"found {opened_fk!r}",
    )
    ck.check(
        "ck_groups_chat_history_both_or_neither" in check_constraints,
        "CHECK ck_groups_chat_history_both_or_neither exists",
        "constraint missing",
    )
    history_place = "every line about a chat's past messages sits in its group's container"
    history_agrees = "a group's past messages are open exactly when its chat's newest line about them says so"
    # `kind::text`, so a database without the labels reads zero, never an error.
    history_kinds = "p.kind::text IN ('chat_history_opened', 'chat_history_closed')"
    if (
        {"groups", "gatherings", "posts"} <= tables
        and "kind" in columns["posts"]
        and "chat_history_opened_at" in columns["groups"]
    ):
        stray_history = await scalar(
            conn,
            f"SELECT count(*) FROM posts p WHERE {history_kinds} AND NOT EXISTS ("
            "SELECT 1 FROM gatherings g WHERE g.id = p.gathering_id "
            "AND g.gathering_type::text = 'group_media' AND g.owning_group_id IS NOT NULL)",
        )
        ck.check(stray_history == 0, history_place, f"{stray_history} elsewhere")
        disagreeing = await scalar(
            conn,
            "SELECT count(*) FROM groups gr WHERE (gr.chat_history_opened_at IS NOT NULL) <> "
            "(COALESCE((SELECT p.kind::text FROM posts p JOIN gatherings g ON g.id = p.gathering_id "
            f"WHERE g.owning_group_id = gr.id AND g.gathering_type::text = 'group_media' AND {history_kinds} "
            "ORDER BY p.created_at DESC, p.id DESC LIMIT 1), 'chat_history_closed') = 'chat_history_opened')",
        )
        ck.check(disagreeing == 0, history_agrees, f"{disagreeing} group(s) otherwise")
    else:
        ck.check(False, history_place, "groups.chat_history_opened_at or posts.kind missing")
        ck.check(False, history_agrees, "groups.chat_history_opened_at or posts.kind missing")

    # --- The family chat is the timeline (CK-117, 0046) ------------------------
    # Whether a message's gathering was hidden from anyone as it was sent, when
    # a gathering was last shown again, and the instant the timeline began
    # (database-schema decision 63). A stamp left NULL is a message from before
    # it, which stays in its gathering's own chat.
    print("\n-- the timeline: what was hidden, and since when (CK-117, 0046) --")
    assert_columns(ck, columns, "posts", nullable=("hidden_when_sent",))
    assert_columns(ck, columns, "gatherings", nullable=("shown_again_at",))
    assert_columns(ck, columns, "chat_timeline", not_null=("id", "starts_at"))
    for name in ("ck_posts_hidden_stamp_on_a_message", "ck_chat_timeline_one_row"):
        ck.check(name in check_constraints, f"CHECK {name} exists", "constraint missing")
    one_start = "chat_timeline holds exactly one row"
    stamped_since = "no message carries a hidden stamp from before the timeline began"
    if "chat_timeline" in tables and "hidden_when_sent" in columns["posts"]:
        starts = await scalar(conn, "SELECT count(*) FROM chat_timeline")
        ck.check(starts == 1, one_start, f"{starts} row(s)")
        early = await scalar(
            conn,
            "SELECT count(*) FROM posts p WHERE p.hidden_when_sent IS NOT NULL "
            "AND p.created_at < (SELECT min(starts_at) FROM chat_timeline)",
        )
        ck.check(early == 0, stamped_since, f"{early} message(s)")
    else:
        for label in (one_start, stamped_since):
            ck.check(False, label, "chat_timeline or posts.hidden_when_sent missing")
    # Somebody can be left out of a group's gathering alone: not of the group's
    # own chat, and not of a gathering that belongs to nobody's group.
    in_a_group = "g.owning_group_id IS NOT NULL AND g.gathering_type::text <> 'group_media'"
    hid = "only a message in a group's gathering was ever hidden as it was sent"
    again = "only a group's gathering was ever shown again"
    if "hidden_when_sent" in columns["posts"] and "shown_again_at" in columns["gatherings"]:
        strays = await scalar(
            conn,
            "SELECT count(*) FROM posts p JOIN gatherings g ON g.id = p.gathering_id "
            f"WHERE p.hidden_when_sent AND NOT ({in_a_group})",
        )
        ck.check(strays == 0, hid, f"{strays} message(s) elsewhere")
        strays = await scalar(
            conn, f"SELECT count(*) FROM gatherings g WHERE g.shown_again_at IS NOT NULL AND NOT ({in_a_group})"
        )
        ck.check(strays == 0, again, f"{strays} elsewhere")
    else:
        for label in (hid, again):
            ck.check(False, label, "posts.hidden_when_sent or gatherings.shown_again_at missing")

    # --- A group's description, and the links a person opened (CK-119.2, 0048) --
    # A few words about a group, or none; and that a person opened a group's
    # link, by the link's id and never its token (database-schema decision 65).
    print("\n-- a group's description and the links a person opened (CK-119.2, 0048) --")
    assert_columns(ck, columns, "groups", nullable=("description",))
    ck.check(
        "ck_groups_description_length" in check_constraints,
        "CHECK ck_groups_description_length exists",
        "constraint missing",
    )
    opening_columns = columns.get("group_link_openings", {})
    ck.check(
        opening_columns == {"id": False, "link_id": False, "person_id": False, "created_at": False},
        "group_link_openings holds id, link_id, person_id and created_at, and nothing else",
        f"found {opening_columns!r}",
    )
    opening_link = await fk_rule(conn, "fk_group_link_openings_link_id")
    opening_person = await fk_rule(conn, "fk_group_link_openings_person_id")
    ck.check(
        opening_link is not None
        and tuple(opening_link[:2]) == ("group_links", "c")
        and opening_person is not None
        and tuple(opening_person[:2]) == ("people", "a"),
        "group_link_openings goes with its link, and nothing cascades from its person",
        f"found {opening_link!r}, {opening_person!r}",
    )
    opening_unique = await index_shape(conn, "uq_group_link_openings_link_id_person_id")
    ck.check(
        opening_unique is not None
        and "UNIQUE" in opening_unique[1]
        and opening_unique[1].endswith("(link_id, person_id)"),
        "a person opened a link once: group_link_openings (link_id, person_id) is unique",
        f"found {opening_unique!r}",
    )
    opening_index = await index_shape(conn, "ix_group_link_openings_person_id")
    ck.check(
        opening_index is not None and opening_index[1].endswith("(person_id)"),
        "index ix_group_link_openings_person_id is on group_link_openings (person_id)",
        f"found {opening_index!r}",
    )
    opened_by_gone = "no opened link is kept for a deleted account"
    if {"group_link_openings", "people"} <= tables:
        kept = await scalar(
            conn,
            "SELECT count(*) FROM group_link_openings o JOIN people p ON p.id = o.person_id "
            "WHERE p.anonymized_at IS NOT NULL",
        )
        ck.check(kept == 0, opened_by_gone, f"{kept} kept")
    else:
        ck.check(False, opened_by_gone, "a table is missing")

    # --- Alerts (CK-119, 0047) -------------------------------------------------
    # The devices that asked, what each person chose, the chats they muted, and
    # what waits to be sent (database-schema decision 64). What waits names a
    # row by its id, and nobody and nothing by name.
    print("\n-- alerts: devices, choices, mutes and what waits (CK-119, 0047) --")
    kinds = await enum_labels(conn, "alert_kind")
    ck.check(
        kinds == ["message", "photo", "invitation", "request", "admitted"],
        "alert_kind holds message, photo, invitation, request, admitted",
        f"found {kinds!r}",
    )
    assert_columns(
        ck,
        columns,
        "alert_devices",
        not_null=("person_id", "session_id", "address", "p256dh", "auth", "shows_words", "failures", "created_at", "seen_at"),
        nullable=("retry_at",),
    )
    assert_columns(
        ck,
        columns,
        "alert_settings",
        not_null=("messages", "photos", "invitations", "requests"),
        nullable=("quiet_from", "quiet_to"),
    )
    assert_columns(
        ck,
        columns,
        "alert_events",
        not_null=("kind", "due_at", "expires_at"),
        nullable=("post_id", "media_id", "gathering_id", "join_request_id", "claimed_at"),
    )
    assert_columns(ck, columns, "alert_holds", not_null=("through_at", "through_id", "until"))
    for table, key in (
        ("chat_mutes", ["person_id", "gathering_id"]),
        ("alert_settled", ["event_id", "device_id"]),
        ("alert_holds", ["device_id", "gathering_id"]),
    ):
        found = await pk_columns(conn, f"pk_{table}")
        ck.check(found == key, f"{table} is keyed on ({', '.join(key)})", f"found {found!r}")
    # 'c' goes with its row, 'a' has no rule: a device goes with its sign-in,
    # and what waits goes with the message, the photo or the request it is of.
    for table, rules in (
        ("alert_devices", {"person_id people a", "session_id sessions c"}),
        ("alert_settings", {"person_id people a"}),
        ("chat_mutes", {"person_id people a", "gathering_id gatherings a"}),
        (
            "alert_events",
            {"post_id posts c", "media_id media c", "join_request_id group_join_requests c", "gathering_id gatherings a"},
        ),
        ("alert_settled", {"event_id alert_events c", "device_id alert_devices c"}),
        ("alert_holds", {"device_id alert_devices c", "gathering_id gatherings a"}),
    ):
        found = {
            row[0]
            for row in await conn.execute(
                text(
                    "SELECT a.attname || ' ' || c.confrelid::regclass::text || ' ' || c.confdeltype::text "
                    "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
                    "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1] "
                    "WHERE t.relname = :t AND c.contype = 'f'"
                ),
                {"t": table},
            )
        }
        ck.check(found == rules, f"{table}: each foreign key and its delete rule", f"found {sorted(found)!r}")
    for column in ("session_id", "address"):
        found = await index_shape(conn, f"uq_alert_devices_{column}")
        ck.check(
            found is not None and "UNIQUE" in found[1],
            f"alert_devices.{column} is unique",
            f"found {found!r}",
        )
    for name in (
        "ck_alert_settings_quiet_hours_both_or_neither",
        "ck_alert_settings_quiet_hours_differ",
        "ck_alert_events_names_its_one_subject",
    ):
        ck.check(name in check_constraints, f"CHECK {name} exists", "constraint missing")
    waiting = set(columns.get("alert_events", {}))
    ck.check(
        waiting
        == {
            "id",
            "kind",
            "post_id",
            "media_id",
            "gathering_id",
            "join_request_id",
            "created_at",
            "due_at",
            "looked",
            "claimed_at",
            "expires_at",
        },
        "what waits to be sent names no person and holds no word",
        f"found {sorted(waiting)!r}",
    )
    their_own = "every device's sign-in is its own person's"
    a_day = "nothing waits to be sent for longer than a day"
    readable = "nobody has muted a chat they can't read"
    departed = "no device, choice or muted chat is a deleted account's"
    if {"alert_devices", "alert_settings", "chat_mutes", "alert_events", "sessions", "people"} <= tables:
        count = await scalar(
            conn,
            "SELECT count(*) FROM alert_devices d JOIN sessions s ON s.id = d.session_id "
            "WHERE s.person_id <> d.person_id",
        )
        ck.check(count == 0, their_own, f"{count} device(s)")
        count = await scalar(
            conn, "SELECT count(*) FROM alert_events WHERE expires_at > created_at + interval '1 day'"
        )
        ck.check(count == 0, a_day, f"{count} event(s)")
        count = await scalar(
            conn,
            "SELECT count(*) FROM chat_mutes c JOIN gatherings g ON g.id = c.gathering_id "
            "JOIN people p ON p.id = c.person_id WHERE NOT CASE WHEN g.gathering_type::text = 'group_media' "
            "THEN EXISTS (SELECT 1 FROM memberships m "
            "WHERE m.group_id = g.owning_group_id AND m.person_id = p.id) "
            "ELSE g.host_account_id IS NOT DISTINCT FROM p.account_id "
            "OR EXISTS (SELECT 1 FROM gathering_invitations i WHERE i.gathering_id = g.id AND i.person_id = p.id) "
            "OR EXISTS (SELECT 1 FROM gathering_co_hosts h "
            "WHERE h.gathering_id = g.id AND h.account_id = p.account_id) END",
        )
        ck.check(count == 0, readable, f"{count} mute(s)")
        count = await scalar(
            conn,
            "SELECT count(*) FROM people p WHERE p.anonymized_at IS NOT NULL AND ("
            "EXISTS (SELECT 1 FROM alert_devices d WHERE d.person_id = p.id) "
            "OR EXISTS (SELECT 1 FROM alert_settings a WHERE a.person_id = p.id) "
            "OR EXISTS (SELECT 1 FROM chat_mutes c WHERE c.person_id = p.id))",
        )
        ck.check(count == 0, departed, f"{count} person(s)")
    else:
        for label in (their_own, a_day, readable, departed):
            ck.check(False, label, "a table is missing")

    # --- Informational -----------------------------------------------------
    print("\n-- row counts (informational, not assertions) --")
    # `media` joins the list at CK-34, the phase that first writes it: a
    # count above zero is a fact to record against the baseline, never a
    # failure — and pending rows come and go with the reap.
    # `groups` and `memberships` join at CK-45, the phase that first writes
    # them (the tables have existed since 0001): a count above zero is the
    # baseline to record, never a failure.
    # `gathering_co_hosts` joins at CK-68 (0027): a count is the baseline
    # to record — zero on the deploy until (hx) makes the first co-host.
    # `billing_customers` and `subscriptions` join at CK-73 (0029): zero on
    # the deploy until check (iq) buys the first plan with a test card.
    for table in (
        "people",
        "accounts",
        "gatherings",
        "media",
        "groups",
        "memberships",
        "gathering_co_hosts",
        # `group_co_admins` joins at CK-75 (0032): a count is the baseline to
        # record — zero on the deploy until (jp) makes the first co-admin.
        # The three reaped group tables deliberately do NOT join: a count of
        # an ephemeral table flaps on an idle database (the CK-24 rule).
        "group_co_admins",
        # `gathering_member_places` joins at CK-77 (0034): zero on the deploy
        # until (kb) makes the first choice.
        "gathering_member_places",
        # `gathering_outside_alert_dismissals` joins at CK-92 (0037): zero on
        # the deploy until someone dismisses the line at the top. Never
        # reaped — a dismissal is a person's choice, kept (not in
        # EPHEMERAL_TABLES).
        "gathering_outside_alert_dismissals",
        # `posts` joins at CK-102 (0038), the phase that first writes it (the
        # table has stood since 0001 with no writer): messages and the lines
        # the chat writes itself — zero on the deploy until a throwaway
        # writes one. A held message is deleted by the sweep at its window,
        # so the count can fall; never a failure.
        "posts",
        # `post_reactions` and `chat_read_positions` join at CK-104 (0039),
        # written since CK-105's screens. Neither is reaped; each falls with
        # what it hangs on.
        "post_reactions",
        "chat_read_positions",
        # The three of 0047 (CK-119) a person made; what waits to be sent
        # does not join, being a thing of minutes.
        "alert_devices",
        "alert_settings",
        "chat_mutes",
        "billing_customers",
        "subscriptions",
    ):
        if table in tables:
            ck.info(f"{table} rows", await scalar(conn, f"SELECT count(*) FROM {table}"))
        else:
            ck.info(f"{table} rows", "table missing")


async def main() -> int:
    url, connect_args, notes = resolve_target()
    # Output stays ASCII-only: a Windows console under cp1252 raises
    # UnicodeEncodeError on an em dash, and a verifier must not fail for
    # cosmetic reasons.
    print(f"covey-keep schema verifier - expecting migration head {EXPECTED_REVISION}")
    for note in notes:
        print(f"  {note}")

    # Hidden parameters (CK-107): an assertion's failed statement prints in the
    # operator's terminal, and its parameters could be a deployed row's values.
    engine = create_async_engine(url, connect_args=connect_args, hide_parameters=True)
    ck = Checks()
    try:
        async with engine.connect() as conn:
            await verify(conn, ck)
    finally:
        await engine.dispose()

    print(f"\n{ck.passed} passed, {ck.failed} failed")
    return 1 if ck.failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

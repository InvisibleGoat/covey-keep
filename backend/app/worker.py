"""The ingest worker — the second Render service (CK-35), processing
photographs since CK-36.

    python -m app.worker            # poll forever (the Render start command)
    python -m app.worker --once     # drain what is claimable now, then exit

This process holds the WORKER credential and nothing else (media pipeline
record §8, §11.1): its configuration is `WorkerSettings` — eight values,
seven of them required (the backup bucket's name the seventh, CK-114) and
one boolean switch (CK-59, below) — and it never imports `app.db` or
constructs the web `Settings`, so it boots with no SESSION_SECRET and
neither web credential in its environment (pinned by test in a subprocess
with exactly the seven set). The web service, in turn,
has no field for this credential. Neither service holds the other's keys,
structurally.

WHAT IT DOES WITH A CLAIMED ROW (CK-36; services/ingest.py has the order
and every failure mode): reads the original from quarantine, decodes it,
applies its EXIF orientation, strips every byte of metadata, renders the
three derivative layers, writes them to the published bucket, moves the
row to `ready` with the derivative rows and the gathering's `total_bytes`
in ONE transaction — and only after that commit deletes the quarantine
original. A row that cannot be processed (missing object, not a
photograph, oversized) is dead-lettered on its first attempt, and its
original is deleted after THAT commit. Both deletions happen HERE, after
`db.commit()`, never inside the transaction: a crash between the commit
and the delete costs a lingering original the 24-hour lifecycle rule
collects; a crash in the other order would cost the photograph. Deleting
an already-absent object is a success — Render runs two workers for ~61
seconds on every deploy (CK-35's check (cw)), and `SKIP LOCKED` protects
the row, not a delete a slow-dying predecessor issues.

AND SINCE CK-54 IT DESTROYS ONE. A row the API has marked `destroying` is
claimed by the same mechanism and settled by services/ingest.py::
handle_destroying: the three published objects are deleted FIRST and
`destroyed` is committed only after — the inverse of the publish order,
and for the mirror-image reason (a row claiming destruction while its
bytes remain is the one promise this routine exists to keep). Nothing is
deleted from quarantine afterwards: that original went at `ready`. The
count moved when the API marked the row, never here.

AND SINCE CK-59 IT SWEEPS THE BIN — DARK UNTIL SWITCHED ON. The bin has
two clocks and only one of them moved (bin record §6.1): a removed
photograph stops being visible to its uploader after REMOVED_BIN and
went on occupying storage and charging the keeper forever, because
nothing destroyed one on a clock. The sweep is what makes the two clocks
coincide: from an IDLE poll, and only then — the queue always drains
first — once per SWEEP_INTERVAL, it asks services/destruction.py::
sweep_expired_bin to mark at most SWEEP_BATCH removed photographs whose
window has closed, row by row through the ONE marking statement, and
then drains the marks it made before it sleeps. IT MARKS; THE DESTROY
STEP ABOVE DESTROYS, exactly as it does for a row a person marked — one
destruction in the code, one decrement. It runs ONLY when
`WorkerSettings.sweep_enabled` is on, and that defaults to OFF: the
seventh worker variable, a boolean that grants no powers (the six-value
rule keeps a credential out of this process, and is untouched), and
buys an off-switch for the first automatic destruction path in the
product, reachable from the dashboard without a code deploy. One INFO
line per pass that marked anything, carrying the count and nothing
else; a pass that marked nothing logs nothing. SINCE CK-102 THE SAME PASS
DELETES THE CHAT'S HELD MESSAGES past `removed_at + REMOVED_BIN`
(services/destruction.py::sweep_expired_messages, one statement), under the
same switch, with its own try and its own count line.

AND SINCE CK-114 IT BACKS UP EVERY PHOTO, for CoveyKeep's own failures. The
publish step writes a copy of the print-size layer into the private backup
bucket BEFORE the row goes `ready` (and stamps `backed_up_at` in the ready
statement); the destroy step deletes that copy after the three published
objects and before `destroyed` is committed; and the BACKUP PASS — always
on, from an idle poll, a batch at a time (BACKUP_BATCH, BACKUP_INTERVAL) —
copies every `ready` photo still waiting for one: those ready before CK-114,
and a lost copy the restore script re-opened. After a dead-letter commits,
any copy an earlier attempt wrote is deleted with the original. So no photo
is ready without its backup, and no backup outlives its photo.

AND SINCE CK-83b A SECOND LADDER: UPLOADED COVERS. A cover picture an
organiser uploads for a gathering or a group is a `cover_images` row — its
own job, never a photograph — and services/cover_ingest.py runs it through
the same rules: claim, retry, dead-letter, release on a rejected credential,
and destruction in CK-54's order. At `ready` it becomes its subject's cover
in a transaction that holds the subject's lock (the latest act wins —
services/covers.py); its quarantine original is deleted after that commit,
here, as a photograph's is. ONE LOOP SERVES BOTH LADDERS, AND NEITHER WAITS
BEHIND THE OTHER: every pass of `run` asks `poll_once` (the media ladder,
exactly as it was) and then `poll_cover_once` — ONE OF EACH PER PASS — so a
cover job waits behind at most one photograph however long the photo queue
is, and a burst of covers delays a photograph by at most one cover job.
`--once` drains both: it exits at the first pass where neither settled
anything.

`publication_state` moves here only where the gathering resolves open
(CK-41 — `pending → live` inside the ready transaction, the ladder in
services/publication.py applied, never approval inferred from completion;
record §5) and never on a failure path; where it resolves gated the row
waits for the host's review (CK-43, api/media.py). Since CK-43 the same
statement stamps `published_at` and leaves the publisher NULL.

TWO SERVICES, ONE DATABASE — the rules that must hold from this service's
first deploy (record §8), each enforced here or in render.yaml:

1. ONLY THE WEB SERVICE RUNS MIGRATIONS. This worker has no pre-deploy step
   and no migration code path; a push to `develop` deploys both services,
   and two `alembic upgrade head` processes racing one database would fail
   on the first deploy after the worker exists.
2. THE WORKER TOLERATES A SCHEMA THE WEB SERVICE HAS NOT FINISHED MIGRATING.
   A poll that fails because a table or column is not there yet — or because
   the database is unreachable — is logged and retried after the idle
   interval — the IDLE interval, deliberately, and not MISCONFIGURED_BACKOFF
   (CK-62 left it alone: picking up the moment the schema lands is the
   point of this rule). The worker never crash-loops on it (pinned by test
   against a real missing column, and pinned at the idle interval).
3. A DEPLOY LANDS MID-JOB, and that is normal. The claim service's reclaim
   rule (services/ingest.py) makes a stalled row claimable again after
   RECLAIM_AFTER; SIGTERM sets the stop flag so the current poll finishes
   before the process exits.

The loop is thin on purpose (the claim and its outcomes are testable on
their own in services/ingest.py): claim one row, settle it, and repeat while
work remains — draining continuously — then sleep IDLE_POLL seconds,
jittered, when the queue is empty (record §6.2). A rejected credential
(ingest.Outcome.MISCONFIGURED) backs off like an empty queue instead of
draining, with a loud log line, so a mistyped dashboard value does not
hammer the store.

AMENDED AT CK-62 — the paragraph above stands as it was written at CK-35,
and from CK-35 to CK-62 its first half was true and its second half was
not. `Poll.BACKOFF` was returned on MISCONFIGURED and branched on nowhere:
`run` fell through to the same IDLE_POLL sleep an empty queue gets, so the
worker DID back off exactly like an empty queue — and when the condition
is one only a human editing the dashboard can clear, backing off like an
empty queue IS hammering the store: a doomed claim, a doomed HEAD, a
release and an ERROR line every ~5 s until someone fixes the value. The
stated purpose — "so a mistyped dashboard value does not hammer the
store" — was not achieved. Check (gx) measured it on 2026-09-25: 24
minutes of a rejected credential, one release line every ≈5 s (≈288
store calls), the row unpenalised throughout — `attempts` 0,
`available_at` fixed — so no data was ever at risk; the cost was the
traffic and the log. The two halves of the sentence were in tension and
each read fine alone, which is how it survived — the third surface in a
week to describe behaviour the code did not have (CK-55's assertion
label, CK-57's `last_error`, this). Since CK-62 the loop branches on
BACKOFF and sleeps MISCONFIGURED_BACKOFF — a minute, jittered — whose
comment carries the reasoning, chiefly that the fix path (editing
R2_WORKER_* on Render) redeploys the worker, so the interval is never on
the recovery path and costs no responsiveness. NOT_READY deliberately
keeps the idle interval (rule 2 above, and `run`).

DATA-HANDLING: this process is the first component able to destroy an
uploaded photograph, and the order is the whole of its discipline — on the
ingest path derivatives are committed before the original is deleted,
never the reverse; on the destruction path the published objects are
deleted before `destroyed` is committed, never the reverse. The two orders
are opposite and both are deliberate (services/ingest.py says why each
way round). Since CK-54 the photographs it destroys include photographs of
children; until CK-59 every one of them was chosen by a person through
api/media.py, and with the sweep switched on this process also marks, on
a clock, the removed photographs whose retrieval window has closed — the
first destruction in the product nobody asked for, which is why the
switch ships off, why the sweep marks only (every destruction still
passes through the one audited routine), and why its one log line is a
count. Log lines carry media ids,
outcomes and byte counts — a row id is not personal data and a key is a
function of it. Never a URL, never a key id, never a person, never the
contents of anything, and never a filename, caption or tag: a destroyed
row keeps its words and this worker never reads them. The cover ladder's
lines (CK-83b) carry a cover image's id and its outcome in the same terms —
never a key, a URL, the subject or the uploader. Uploads on the dev deploy
remain Steven's own test images (private-alpha scope).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import signal
import sys
import time
from datetime import datetime, timezone
from enum import Enum
from typing import Awaitable, Callable, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import WorkerSettings
from app.models import MediaStatus, PublicationState
from app.services import alert_events, alerts, cover_ingest, destruction, ingest
from app.services.storage import WorkerClient, worker_client

# Five seconds when idle, jittered (record §6.2): a fleet of workers restarted
# together must not poll in lockstep.
IDLE_POLL = 5.0
IDLE_JITTER = 1.0

# THE BACKOFF (CK-62) — the sleep after a poll that found the worker
# misconfigured: `Poll.BACKOFF`, the loop's answer to ingest.Outcome.
# MISCONFIGURED, the store having rejected the WORKER credential and the
# row having been released unpenalised. No poll will succeed until a human
# edits R2_WORKER_* in the worker's dashboard. Sixty seconds is a CHOICE,
# not a derived number, and it rests on three facts:
#
#   1. The condition is human-clearable only. Nothing this process does can
#      fix a mistyped dashboard value, so every poll before the fix is a
#      doomed store call and an ERROR line — and nothing else.
#   2. Responsiveness is not at stake. Editing R2_WORKER_* on Render
#      triggers a redeploy: a fresh process that polls immediately. This
#      interval is therefore NEVER on the recovery path; nothing anyone
#      waits on gets slower by making it longer. That is what makes the
#      fix nearly free, and it is why the number could be larger — a
#      minute is the smallest one that still does the job.
#   3. A minute cuts the store traffic and the log volume roughly
#      twelvefold against IDLE_POLL (≈12 lines an hour instead of ≈720)
#      while still proving liveness to anyone watching the log: a line a
#      minute says the worker is up and still refused.
#
# Jittered the same way as the idle delay — ± IDLE_JITTER, an absolute
# offset — so several workers that woke together cannot call the store
# together (`_jittered` says why the offset does not scale). NOT
# RETRY_BACKOFF: that ladder is per-row retry timing (`attempts`,
# `available_at`) and this is loop pacing — one number answering two
# unrelated questions would let a change to either silently move the
# other. Its first rung happens to be a minute too; that is coincidence,
# not coupling, and the two must not be merged on the strength of it.
#
# What was true from CK-35 to CK-62: BACKOFF was returned and branched on
# nowhere, so it fell through to the idle sleep — ~5 s, identical to an
# empty queue — while the enum comment said "sleep, retry, shout" and the
# log line said "backing off". Check (gx) measured it on 2026-09-25: 24
# minutes of a rejected credential at one release line every ≈5 s, ≈288
# doomed store calls, the row unpenalised throughout. The loop now
# branches on BACKOFF (run, the loop tail), and the three surfaces agree.
MISCONFIGURED_BACKOFF = 60.0

# THE SWEEP (CK-59; bin record §6) — off unless WorkerSettings.sweep_enabled,
# and when on, run only from an IDLE poll so the queue always drains first.
# The interval and the batch, and why each is what it is:
#
# SWEEP_INTERVAL. The clock being swept is thirty days, so the sweep's lag
# is invisible at any interval measured in minutes — a row's window closes
# at a known instant and nobody is waiting on the next quarter-hour. Fifteen
# minutes is short enough that an operator who turns the switch on sees the
# first INFO line at once (the first pass runs at the first idle poll after
# boot, and the service restarts on the change) and a backlog is visibly
# moving within the hour, and long enough that the pass is a rounding error
# on the database: one SELECT per quarter-hour when there is nothing to do.
#
# SWEEP_BATCH. Every mark becomes a destroy job on the same claim queue, and
# claim_next orders by created_at across BOTH ladders — a marked row is
# older than any fresh upload, so a pass's marks are all claimed before the
# next photograph someone adds. The batch therefore bounds the claim-to-ready
# latency a pass adds to a fresh upload: at roughly 0.55 s per destruction
# (the window CK-56 measured on the deploy), twenty is about 11 s, inside
# record §6.3's 60 s p95 with margin. The throughput that buys — 80 an hour,
# 1,920 a day — exceeds any plausible rate at which a bin ages out by orders
# of magnitude; a backlog of ten thousand (someone binned ten thousand and
# waited a month) drains in about five days, and the immediate path for
# that case is the bin surface's empty-the-bin (Phase C), not this clock.
SWEEP_INTERVAL = 15 * 60.0  # seconds, on the monotonic clock `run` is given
SWEEP_BATCH = 20

# THE BACKUP PASS (CK-114; services/ingest.py, BACKUP PASS) — always on: it
# copies and never deletes, so it needs no switch. Like the sweep it runs
# only from an IDLE poll, so the queue always drains first. Its two numbers,
# read against the sweep's:
#
# BACKUP_BATCH. While a pass runs, the loop polls for nothing else, so the
# batch bounds how long a fresh upload can wait behind it. A copy is a read
# and a write of the print-size copy (about a megabyte each way; ≈0.5–1 s on
# R2 from Render), where a sweep mark is two statements — so half the
# sweep's batch: ten copies, ≈5–10 s, inside record §6.3's 60 s p95 with
# margin, as the sweep's twenty marks are at ≈11 s.
#
# BACKUP_INTERVAL. A pass that copied something, or stopped short of the end
# of the queue, is followed by another at the NEXT idle poll — so a backlog
# (the dev deploy's photos ready before this phase; production starts with
# none) drains as fast as an idle worker allows, a batch at a time, with a
# poll between batches. Once a pass finds nothing to copy, the next waits the
# sweep's fifteen minutes: after the backlog, a photo waits for the pass only
# when the restore script has re-opened a lost copy, and nobody waits on that
# quarter-hour; when idle it costs one SELECT and one count a quarter-hour.
BACKUP_BATCH = 10
BACKUP_INTERVAL = 15 * 60.0  # seconds, on the monotonic clock `run` is given

log = logging.getLogger("covey-keep.worker")


class Poll(str, Enum):
    PROCESSED = "processed"  # one row settled; poll again at once
    IDLE = "idle"  # nothing claimable; sleep
    # The database is unreachable or unmigrated: sleep the IDLE interval,
    # retry. The idle interval deliberately (CK-62) — this worker starts
    # before the web service has finished migrating and must pick up the
    # moment the schema lands; `run`'s loop tail says why it stays short.
    NOT_READY = "not_ready"
    # The store rejected the worker credential: shout (one ERROR line per
    # pass), sleep MISCONFIGURED_BACKOFF — a minute, NOT the idle interval
    # — retry. From CK-35 to CK-62 this member was returned and never
    # branched on, so it slept the idle interval while this comment said
    # otherwise; the constant's comment has the measurement.
    BACKOFF = "backoff"


# The failures a poll survives: every SQLAlchemy/DBAPI error (an undefined
# table or column surfaces as ProgrammingError; a dropped connection as
# OperationalError/InterfaceError), the OS-level connection failures asyncpg
# raises unwrapped, and a connect timeout.
_NOT_READY_ERRORS = (SQLAlchemyError, OSError, TimeoutError)


async def poll_once(
    session_factory: async_sessionmaker[AsyncSession],
    client: WorkerClient,
    now: Optional[datetime] = None,
) -> Poll:
    """One claim and its outcome. Two commits: the claim (so the row lock
    is held for the claim alone) and the outcome — and after a terminal
    outcome has committed, the deletion of the quarantine original.

    The `ready` line carries the claim-to-ready time in milliseconds (CK-37):
    record §6.3 states its p95 target on claim-to-ready, and until CK-37
    nothing the worker emitted could measure it — `claimed_at` is cleared at
    the outcome, and the first live figure (4.712 s, CK-36) came from
    sampling the row at 50 ms. Measured on a monotonic clock from the start
    of the claim to the ready COMMIT; the original's deletion comes after
    and is not part of it."""
    now = now or datetime.now(timezone.utc)
    started = time.monotonic()
    try:
        async with session_factory() as db:
            row = await ingest.claim_next(db, now)
            await db.commit()
            if row is None:
                return Poll.IDLE
            if row.claimed_at is None:
                # Dead-lettered at reclaim: abandoned MAX_ATTEMPTS times.
                # EVERY real claim stamps `claimed_at` and every reclaim
                # dead-letter clears it, on both ladders — which is why the
                # test is the stamp and not the rung (CK-54: a destroy job
                # that gives up stays at `destroying`, so "the rung is
                # failed" is true on the ingest ladder alone). The terminal
                # state is committed; an upload's original goes now, and a
                # destruction has none to delete.
                log.warning("media %s dead-lettered at reclaim: %s", row.id, row.last_error)
                if row.status == MediaStatus.FAILED:
                    await _delete_original(client, row)
                    await _delete_failed_backup(client, row)
                return Poll.PROCESSED
            if row.status == MediaStatus.DESTROYING:
                outcome = await ingest.handle_destroying(db, client, row, now)
            else:
                outcome = await ingest.handle_claimed(db, client, row, now)
            await db.commit()
            elapsed_ms = round((time.monotonic() - started) * 1000)
    except _NOT_READY_ERRORS as exc:
        log.warning(
            "poll failed (%s): the database is unreachable or the schema is not "
            "migrated yet; retrying after the idle interval",
            exc.__class__.__name__,
        )
        return Poll.NOT_READY

    if outcome is ingest.Outcome.MISCONFIGURED:
        # Logged on EVERY pass the condition holds, deliberately (CK-62): an
        # actively broken worker should be seen recurring in its log, and the
        # backoff interval already made this one line a minute instead of
        # one every five seconds. If hours of a rejected credential ever
        # make a line a minute too much, that is a question about
        # rate-limiting the line — a separate one, not answered here.
        log.error(
            "media %s: the store rejected the worker credential — R2_WORKER_* is "
            "misconfigured; the row is released unpenalized with the reason in "
            "last_error, and the worker polls again in about %d s "
            "(MISCONFIGURED_BACKOFF, not the idle interval): only a dashboard "
            "edit clears this, and that edit redeploys the worker",
            row.id,
            MISCONFIGURED_BACKOFF,
        )
        return Poll.BACKOFF
    if outcome is ingest.Outcome.READY:
        # Committed: three derivative rows, `ready`, total_bytes moved. Only
        # now may the original go (ingest.py, PUBLISH step 5). The attempt
        # number is the row's own, persisted by the ready transaction — the
        # log and the row say the same thing (CK-37).
        log.info(
            "media %s: ready — three layers written (attempt %d, %d ms claim-to-ready)",
            row.id,
            row.attempts,
            elapsed_ms,
        )
        # The gate's answer, applied in that same transaction (CK-41): the
        # gathering resolved open and the row went live, or it resolved
        # gated and the row waits for the host. A state, not a person.
        if row.publication_state is PublicationState.LIVE:
            log.info("media %s: live — the gathering resolves open; nothing waits for the host", row.id)
        else:
            log.info(
                "media %s: %s — the gathering resolves gated; publication is the host's",
                row.id,
                row.publication_state.value,
            )
        await _delete_original(client, row)
    elif outcome is ingest.Outcome.DESTROYED:
        # Committed: the three published objects are gone and their rows
        # with them (CK-54). Nothing follows — the quarantine original was
        # deleted at `ready`, one job earlier. The count moved when the API
        # marked the row, not here.
        log.info(
            "media %s: destroyed — the stored layers are gone (attempt %d, %d ms claim-to-destroyed)",
            row.id,
            row.attempts,
            elapsed_ms,
        )
    elif outcome is ingest.Outcome.DESTROY_ABANDONED:
        # The ladder is spent and the row stays at `destroying`: uncounted,
        # invisible, and owed a bucket operation somebody must do by hand.
        # Loud, because nothing will retry it.
        log.error("media %s: destruction gave up: %s", row.id, row.last_error)
    elif outcome is ingest.Outcome.DEAD_LETTERED:
        log.warning("media %s: dead-lettered (attempt %d): %s", row.id, row.attempts, row.last_error)
        await _delete_original(client, row)
        await _delete_failed_backup(client, row)
    elif outcome is ingest.Outcome.RETRY_SCHEDULED:
        log.warning(
            "media %s: attempt %d failed transiently; next attempt at %s",
            row.id,
            row.attempts,
            row.available_at,
        )
    else:
        log.warning("media %s: claim lost to a reclaim; outcome discarded", row.id)
    return Poll.PROCESSED


async def _delete_original(client: WorkerClient, row) -> None:
    """After a terminal outcome has COMMITTED: delete the quarantine
    original. A failure is logged and is not a failure of the row — the
    lifecycle rule collects what lingers."""
    if await ingest.delete_original(client, row.id):
        log.info("media %s: quarantine original deleted", row.id)
    else:
        log.warning(
            "media %s: quarantine original could not be deleted; the 24-hour lifecycle "
            "rule will remove it",
            row.id,
        )


async def _delete_failed_backup(client: WorkerClient, row) -> None:
    """After a dead-letter has COMMITTED (CK-114): any backup copy an earlier
    attempt wrote goes too, so a failed row keeps none. Silent when it works
    (an absent copy, the usual case, is a success); a failure is logged with
    the id alone, and restore_from_backup.py --check names the copy."""
    if not await ingest.delete_failed_backup(client, row.id):
        log.warning(
            "media %s: a backup copy an earlier attempt may have written could not be deleted; "
            "restore_from_backup.py --check names it",
            row.id,
        )


async def poll_cover_once(
    session_factory: async_sessionmaker[AsyncSession],
    client: WorkerClient,
    now: Optional[datetime] = None,
) -> Poll:
    """ONE CLAIM ON THE COVER LADDER AND ITS OUTCOME (CK-83b) — `poll_once`'s
    shape, on services/cover_ingest.py: two commits (the claim, so the row
    lock is held for the claim alone, and the outcome), then — after a
    terminal upload outcome has committed — the quarantine original's
    deletion. Same answers: PROCESSED, IDLE, NOT_READY (the database
    unreachable, or the schema without `cover_images` yet — the deploy
    window, when a new worker can start before the web service has
    migrated), BACKOFF (a rejected credential). Its lines say "cover image"
    where the media ladder's say "media", and carry an id and an outcome."""
    now = now or datetime.now(timezone.utc)
    started = time.monotonic()
    try:
        async with session_factory() as db:
            row = await cover_ingest.claim_next(db, now)
            await db.commit()
            if row is None:
                return Poll.IDLE
            if row.claimed_at is None:
                # Settled at reclaim, unclaimed (the media ladders' test: the
                # stamp, never the rung). Abandoned MAX_ATTEMPTS times: a
                # failed upload, whose objects go now; a spent destruction,
                # which stays where it is; or a SUPERSEDED upload, settled to
                # `destroying` — the destruction step takes it from the queue.
                if row.status == MediaStatus.FAILED:
                    log.warning("cover image %s dead-lettered at reclaim: %s", row.id, row.last_error)
                    await _delete_cover_original(client, row)
                elif row.last_error is None:
                    log.info(
                        "cover image %s: abandoned while superseded; settled for destruction at reclaim",
                        row.id,
                    )
                else:
                    log.warning("cover image %s: destruction abandoned at reclaim: %s", row.id, row.last_error)
                return Poll.PROCESSED
            if row.status == MediaStatus.DESTROYING:
                outcome = await cover_ingest.handle_destroying(db, client, row, now)
            else:
                outcome = await cover_ingest.handle_claimed(db, client, row, now)
            await db.commit()
            elapsed_ms = round((time.monotonic() - started) * 1000)
    except _NOT_READY_ERRORS as exc:
        log.warning(
            "cover poll failed (%s): the database is unreachable or the schema is not "
            "migrated yet; retrying after the idle interval",
            exc.__class__.__name__,
        )
        return Poll.NOT_READY

    if outcome is cover_ingest.Outcome.MISCONFIGURED:
        log.error(
            "cover image %s: the store rejected the worker credential — R2_WORKER_* is "
            "misconfigured; the row is released unpenalized with the reason in last_error, "
            "and the worker polls again in about %d s (MISCONFIGURED_BACKOFF)",
            row.id,
            MISCONFIGURED_BACKOFF,
        )
        return Poll.BACKOFF
    if outcome is cover_ingest.Outcome.READY:
        # Committed: the two layers written, `ready`, and the subject's cover
        # pointing at it — the image it replaced, if any, retired in the same
        # transaction. Only now may the original go.
        log.info(
            "cover image %s: ready — two layers written and it is its subject's cover "
            "(attempt %d, %d ms claim-to-ready)",
            row.id,
            row.attempts,
            elapsed_ms,
        )
        await _delete_cover_original(client, row)
    elif outcome is cover_ingest.Outcome.SUPERSEDED:
        log.info(
            "cover image %s: superseded by a later act while processing; settled for "
            "destruction after its writes",
            row.id,
        )
    elif outcome is cover_ingest.Outcome.DESTROYED:
        log.info(
            "cover image %s: destroyed — the stored objects are gone (attempt %d, %d ms)",
            row.id,
            row.attempts,
            elapsed_ms,
        )
    elif outcome is cover_ingest.Outcome.DESTROY_ABANDONED:
        log.error("cover image %s: destruction gave up: %s", row.id, row.last_error)
    elif outcome is cover_ingest.Outcome.DEAD_LETTERED:
        log.warning("cover image %s: dead-lettered (attempt %d): %s", row.id, row.attempts, row.last_error)
        await _delete_cover_original(client, row)
    elif outcome is cover_ingest.Outcome.RETRY_SCHEDULED:
        log.warning(
            "cover image %s: attempt %d failed transiently; next attempt at %s",
            row.id,
            row.attempts,
            row.available_at,
        )
    else:
        log.warning("cover image %s: claim lost to a reclaim; outcome discarded", row.id)
    return Poll.PROCESSED


async def _delete_cover_original(client: WorkerClient, row) -> None:
    """After a terminal upload outcome has COMMITTED: the quarantine original
    goes (and, after a dead-letter, any layer a failed write left behind). A
    failure is logged and is not a failure of the row."""
    if await cover_ingest.delete_original(client, row):
        log.info("cover image %s: quarantine original deleted", row.id)
    else:
        log.warning(
            "cover image %s: quarantine original could not be deleted; the 24-hour lifecycle "
            "rule will remove it",
            row.id,
        )


# What a pass of the loop answers when it asked both ladders (CK-83b): it
# settled something if EITHER ladder did — so the loop drains on; otherwise
# the louder condition decides the pace. BACKOFF before NOT_READY because a
# rejected credential is the one condition only a dashboard edit clears (and
# the two ladders share the one credential); NOT_READY before IDLE so that
# `--once` reports a missing table rather than an empty queue, and so the
# deploy window — a new worker before 0036 lands — keeps the idle interval
# and picks the cover ladder up the moment the schema arrives, while the
# media ladder goes on draining in every pass that settles a photograph.
_PRECEDENCE = (Poll.PROCESSED, Poll.BACKOFF, Poll.NOT_READY, Poll.IDLE)


def _pass_outcome(media: Poll, cover: Poll) -> Poll:
    for outcome in _PRECEDENCE:
        if outcome in (media, cover):
            return outcome
    return Poll.IDLE


def _jittered(interval: float) -> float:
    """`interval` ± IDLE_JITTER. The jitter is an absolute offset and not a
    fraction of the interval, because its job is the same at any interval:
    workers that woke together must not call the store together, and a
    second's spread does that whether they slept five seconds or sixty."""
    return random.uniform(interval - IDLE_JITTER, interval + IDLE_JITTER)


def _idle_delay() -> float:
    return _jittered(IDLE_POLL)


def _backoff_delay() -> float:
    return _jittered(MISCONFIGURED_BACKOFF)


async def _sweep(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """One pass of the bin sweep (CK-59), from an idle poll: at most
    SWEEP_BATCH removed photographs past their retrieval window, marked for
    destruction row by row through the one marking statement. Returns the
    count marked — 0 on a failed pass, which is logged and retried at the
    next interval and never kills the loop (the poll's own rule). One INFO
    line when anything was marked, carrying the count and nothing else —
    no id, no filename, no caption (media-pipeline §8's bans) — and
    silence when nothing was: a line every interval forever is a log
    nobody reads."""
    try:
        async with session_factory() as db:
            marked = await destruction.sweep_expired_bin(
                db, datetime.now(timezone.utc), limit=SWEEP_BATCH
            )
    except _NOT_READY_ERRORS as exc:
        log.warning(
            "bin sweep failed (%s): the database is unreachable or the schema is not "
            "migrated yet; retrying after the sweep interval",
            exc.__class__.__name__,
        )
        return 0
    except Exception:  # noqa: BLE001 — the loop's rule: nothing kills the worker
        log.exception("bin sweep raised unexpectedly; the worker keeps polling")
        return 0
    if marked:
        log.info(
            "bin sweep: %d photograph(s) marked for destruction; their retrieval window has closed",
            marked,
        )
    return marked


async def _sweep_messages(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """The message sweep (CK-102; the chat record §6, Q2), in the same pass
    as the bin sweep and under the same switch: every held message past
    `removed_at + REMOVED_BIN` deleted in one statement. Its own try, so a
    failure here is logged and the photo sweep and the loop go on. One INFO
    line when anything was deleted, carrying the count and nothing else —
    no id, no word, no name, no chat — and silence when nothing was."""
    try:
        async with session_factory() as db:
            deleted = await destruction.sweep_expired_messages(db, datetime.now(timezone.utc))
    except _NOT_READY_ERRORS as exc:
        log.warning(
            "message sweep failed (%s): the database is unreachable or the schema is not "
            "migrated yet; retrying after the sweep interval",
            exc.__class__.__name__,
        )
        return
    except Exception:  # noqa: BLE001 — the loop's rule: nothing kills the worker
        log.exception("message sweep raised unexpectedly; the worker keeps polling")
        return
    if deleted:
        log.info("message sweep: %d held message(s) deleted; their 30 days have passed", deleted)


async def _backup_pass(
    session_factory: async_sessionmaker[AsyncSession],
    client: WorkerClient,
    *,
    after=None,
) -> ingest.BackupPass:
    """One backup pass (CK-114), from an idle poll: at most BACKUP_BATCH
    photos waiting for their backup, copied and stamped one by one under each
    row's lock (services/ingest.py). Its lines carry counts alone — never an
    id, a key or a word: one INFO line when it copied anything, a WARNING
    when a photo's print-size copy is missing (the restore script names
    those), and one line when the store stopped it. A pass that fails is
    logged and returns nothing copied, and the worker keeps polling."""
    try:
        async with session_factory() as db:
            result = await ingest.backup_pass(db, client, after=after, limit=BACKUP_BATCH)
    except _NOT_READY_ERRORS as exc:
        log.warning(
            "backup pass failed (%s): the database is unreachable or the schema is not migrated "
            "yet; retrying after the backup interval",
            exc.__class__.__name__,
        )
        return ingest.BackupPass(0, 0, None, after, False, ingest.BackupOutcome.STORE_ERROR)
    except Exception:  # noqa: BLE001 — the loop's rule: nothing kills the worker
        log.exception("backup pass raised unexpectedly; the worker keeps polling")
        return ingest.BackupPass(0, 0, None, after, False, ingest.BackupOutcome.STORE_ERROR)
    if result.copied:
        log.info("backup pass: %d photo(s) backed up; %d still waiting", result.copied, result.waiting)
    if result.missing:
        log.warning(
            "backup pass: %d photo(s) could not be backed up: the print-size copy is missing from "
            "the published bucket; restore_from_backup.py --check names them",
            result.missing,
        )
    if result.stopped is ingest.BackupOutcome.MISCONFIGURED:
        log.error(
            "backup pass: the store rejected the worker credential — R2_WORKER_* is misconfigured "
            "or not scoped to the backup bucket; trying again in about %d s",
            BACKUP_INTERVAL,
        )
    elif result.stopped is ingest.BackupOutcome.STORE_ERROR:
        log.warning("backup pass: the store did not answer; trying again in about %d s", BACKUP_INTERVAL)
    return result


async def run(
    session_factory: async_sessionmaker[AsyncSession],
    client: WorkerClient,
    *,
    stop: asyncio.Event,
    once: bool = False,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    sweep_enabled: bool = False,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """The loop. Drains while work remains; sleeps IDLE_POLL when idle or
    not ready, MISCONFIGURED_BACKOFF after a rejected credential (CK-62);
    never exits on a failed poll. With `once`, returns after the first
    non-PROCESSED poll — 0 if the queue was drained to idle, 1 if the
    database or the credential was not ready — and sleeps on none of them.
    `sleep` is injectable so tests drive it without waiting.

    SINCE CK-83b A "POLL" HERE IS A PASS OVER BOTH LADDERS — `poll_once`,
    then `poll_cover_once`, one job each — and its answer is the louder of
    the two (`_pass_outcome`): PROCESSED if either settled anything, so
    `--once` exits only when both queues are drained.

    THE SWEEP (CK-59) rides the same loop and is OFF unless `sweep_enabled`
    — the seventh worker variable, defaulting to False at every layer. When
    on: from an IDLE poll and never between drains, once per SWEEP_INTERVAL
    on `clock` (monotonic; injectable for the same reason `sleep` is), the
    first pass at the first idle poll after boot; each pass deletes the
    chat's held messages past their window first (CK-102). A pass that marked
    anything is followed by another poll, not a sleep, so the marks it
    made are drained at once — which also means `--once` with the switch
    on sweeps, drains the destructions, and exits at the next idle: the
    operator's sweep from a shell.

    THE BACKUP PASS (CK-114) rides it too, ALWAYS ON (it copies and never
    deletes): from an IDLE poll, after the sweep, at the first idle poll
    after boot and then at the next idle poll for as long as a pass finds
    more to do, else once per BACKUP_INTERVAL; a pass that wants more is
    followed by another poll, not a sleep — so `--once` drains it too, and
    exits at the first idle where the pass found nothing more."""
    last_sweep: Optional[float] = None
    last_backup: Optional[float] = None
    backup_now = False
    backup_after = None
    while not stop.is_set():
        try:
            outcome = await poll_once(session_factory, client)
        except Exception:  # noqa: BLE001 — a worker that dies takes every upload with it
            log.exception("poll raised unexpectedly; the worker keeps polling")
            outcome = Poll.NOT_READY
        # THE COVER LADDER, ONE JOB PER PASS BESIDE THE MEDIA LADDER'S ONE
        # (CK-83b; the module docstring): a cover never waits behind a queue
        # of photographs, and the media ladder above is asked exactly as
        # before. The pass's answer is the louder of the two.
        try:
            cover_outcome = await poll_cover_once(session_factory, client)
        except Exception:  # noqa: BLE001 — the same rule for the second ladder
            log.exception("cover poll raised unexpectedly; the worker keeps polling")
            cover_outcome = Poll.NOT_READY
        outcome = _pass_outcome(outcome, cover_outcome)
        if outcome is Poll.PROCESSED:
            continue
        if (
            outcome is Poll.IDLE
            and sweep_enabled
            and (last_sweep is None or clock() - last_sweep >= SWEEP_INTERVAL)
        ):
            # Stamped before the pass, so a slow or failed pass waits the
            # whole interval rather than running again on the next idle poll.
            last_sweep = clock()
            # The held messages first (CK-102): one statement, no jobs, its
            # own try — so the photo sweep's drain below never skips it and a
            # failure in it never stops the photo sweep.
            await _sweep_messages(session_factory)
            if await _sweep(session_factory) > 0:
                continue  # the marks are claimable now: drain them before sleeping
        if outcome is Poll.IDLE and (
            backup_now or last_backup is None or clock() - last_backup >= BACKUP_INTERVAL
        ):
            last_backup = clock()
            backup = await _backup_pass(session_factory, client, after=backup_after)
            backup_after, backup_now = backup.after, backup.more
            if backup.more:
                continue  # poll once more, then the next batch: an upload waits at most one
        if once:
            return 0 if outcome is Poll.IDLE else 1
        # The pace after a poll that settled nothing (CK-62). BACKOFF — the
        # store rejected the worker credential — sleeps MISCONFIGURED_BACKOFF:
        # nothing this process does can clear that, and the dashboard edit
        # that does redeploys it, so a minute costs nobody anything (the
        # constant's comment has the whole argument). IDLE and NOT_READY
        # share the idle interval, and NOT_READY keeps it DELIBERATELY: it is
        # the database unreachable or unmigrated, and this worker is designed
        # to start before the web service has finished migrating and to pick
        # up as soon as the schema lands (render.yaml's worker block; module
        # docstring rule 2; pinned by test against a real missing column and
        # pinned at the idle interval). A longer sleep there would make a
        # documented behaviour worse. Do not give NOT_READY a backoff.
        await sleep(_backoff_delay() if outcome is Poll.BACKOFF else _idle_delay())
    return 0


async def _alerts(session_factory: async_sessionmaker[AsyncSession], settings: WorkerSettings) -> None:
    """Whether what happens here is kept to be told of, said once as this
    process starts, and the loop that tells (services/alerts.py). Where alerts
    are off, what a deploy that had them on left waiting is dropped: a switch
    turned off, and on again within the day, tells nobody of what was missed."""
    on = settings.alerts_mode == "on"
    alert_events.turn(on)
    if on:
        await alerts.serve(session_factory, settings.alerts_private_key.get_secret_value())
        return
    try:
        async with session_factory() as db:
            await alert_events.forget(db)
            await db.commit()
    except _NOT_READY_ERRORS as exc:
        log.warning("alerts are off; what was waiting could not be dropped (%s)", type(exc).__name__)


async def _serve(settings: WorkerSettings, *, once: bool) -> int:
    # hide_parameters: app/db.py's reason — no line carries a statement's parameters.
    engine = create_async_engine(settings.database_url, hide_parameters=True)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    client = worker_client(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            # Windows: no signal handlers on the event loop; Ctrl-C still
            # raises KeyboardInterrupt into asyncio.run.
            pass
    log.info(
        "ingest worker starting: quarantine=%s published=%s backup=%s once=%s sweep=%s alerts=%s",
        client.quarantine_bucket,
        client.published_bucket,
        client.backup_bucket,
        once,
        "on" if settings.sweep_enabled else "off",
        settings.alerts_mode,
    )
    # ALERTS (CK-119), beside the photo work and never in its way: a task of
    # its own, its sends in threads of its own. With `--once` the photos drain
    # and it goes with them.
    telling = asyncio.create_task(_alerts(session_factory, settings))
    try:
        return await run(
            session_factory,
            client,
            stop=stop,
            once=once,
            sweep_enabled=settings.sweep_enabled,
        )
    finally:
        telling.cancel()
        await asyncio.gather(telling, return_exceptions=True)
        await engine.dispose()
        log.info("ingest worker stopped")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="CoveyKeep ingest worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="drain what is claimable now, then exit (0 = drained to idle, 1 = not ready)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    # Required with no default: a missing value fails HERE, at boot, naming
    # the field — in front of whoever deployed, never at the first claim.
    settings = WorkerSettings()
    return asyncio.run(_serve(settings, once=args.once))


if __name__ == "__main__":
    raise SystemExit(main())

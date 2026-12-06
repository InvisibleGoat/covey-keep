"""Retention — the ephemeral-data reaper (CK-24).

Some rows exist only to carry a short-lived secret or a short-lived request:
magic-link tokens (15 minutes), email-change requests (1 hour), WebAuthn
challenges (5 minutes). Each is single-use, and each carries personal data —
an email address, an IP address, an address typed by someone who may not
control it — that has no reason to outlive the thing it was minted for.
Until CK-24 only the challenges were reaped; the other two tables grew
without bound, so every sign-in ever requested persisted as an address in
the clear bound to an IP (counsel review pack, Finding 1).

ONE mechanism, generic over model and timestamp column, so every customer is
the same one-line call and no table grows a private copy. Customers:

- `magic_link_tokens` and `email_change_requests` (this phase) — keyed off
  `expires_at`, called at the top of the request endpoint that writes each
  table.
- `webauthn_challenges` — passkeys.py's pre-existing opportunistic purge,
  migrated here; same semantics, same grace.
- `gathering_invitations_pending` (CK-25) — the fourth customer, keyed off
  `expires_at` at the top of the invitation-create endpoint.
- `group_invitations_pending`, `group_links` and `group_join_requests`
  (CK-75) — the group's three: the emailed invitation and the link keyed
  off `expires_at`, the join request off `decided_at` (an open request has
  none and is never reaped by age), each at the top of the endpoints that
  write it. The tally arithmetic holds for every one: a decided request is
  reaped an hour after its decision, and the decision is never before its
  creation, so every row counted in a window outlives the window.
- `media` rows still in `pending_upload` (CK-34) — the fifth customer, and
  THE FIRST ROW OF A CONTENT TABLE this mechanism has ever touched. An
  upload intent whose PUT never happened (a cancelled upload, a dropped
  connection, a closed tab — pipeline record §4: normal traffic) holds a
  quota reservation forever unless reaped. Keyed off `created_at` (the
  intent instant; the presigned URL dies PRESIGN_TTL after it) with a
  24-hour grace — the quarantine bucket's own lifecycle ceiling, so the row
  and the object leave on ONE number (record §6.3). Restricted to the
  `pending_upload` rung by the `where` criterion below — see THE SECOND
  INVARIANT.
- `cover_images` rows still in `pending_upload` (CK-83b) — the second
  content table: an uploaded cover's intent nobody confirmed and nothing
  superseded. The media intent reap's shape exactly — keyed off
  `created_at`, the same 24-hour grace (the quarantine bucket's ceiling, so
  the row and the object leave on one number), restricted to the rung by
  `where` — called at the top of the cover upload routes (api/covers.py),
  AFTER the subject's row lock, because its DELETE locks rows other
  subjects' writers may be waiting on. A `ready` cover is never touched.
- Dietary requests after their occurrence passes, and guest→host RSVP notes
  with their contact details (both decided 2026-08-29; neither feature
  exists yet). Future callers — which is why `column` is a parameter: they
  will key off an occurrence date, not an expiry.

THE INVARIANT — read before tuning PURGE_GRACE:

    The purge keys off `expires_at`, NEVER `consumed_at`, and PURGE_GRACE
    must be strictly greater than auth.RATE_WINDOW.

The rate limits in auth.request_link (per email, per IP) and
profile.request_email_change (per person) count rows by `created_at` over
RATE_WINDOW (15 minutes) REGARDLESS of whether the row was consumed or
superseded — the row IS the tally. Deleting rows on consumption, or deleting
expired rows with a grace shorter than the window, silently disables those
limits: an attacker consumes (or merely supersedes — a new request forces
the previous row's `expires_at` to now, no inbox access needed) each token,
and the counter never accumulates. The arithmetic behind the constant:

    magic-link row:   created t, expires t+15m, purgeable from t+1h15m
    email-change row: created t, expires t+1h,  purgeable from t+2h
    superseded row:   expires_at forced to t',  purgeable from t'+1h
    rate window:      t .. t+15m — every row above outlives it

so the tally over any 15-minute window is complete whenever it is read.
Pinned by tests/test_retention.py: PURGE_GRACE > RATE_WINDOW asserted
directly, the limit tripping across a purge, and the counter-example (a
grace inside the window erases the tally).

THE SECOND INVARIANT (CK-34) — a content table is never purged whole:

    `delete(model).where(column < now - grace)` has no notion of which rows
    are ephemeral. Pointed at `media` unchanged it would delete READY,
    PUBLISHED photographs older than the grace — silently, totally, and
    with nothing to notice. So the mechanism refuses that call: a model
    whose every row is ephemeral (EPHEMERAL_TABLES) may be purged by age
    alone; ANY OTHER model must pass a `where` criterion naming the rows
    that are ephemeral, or purge_stale raises before executing anything.

    A reaper that deletes published photographs is worse than no reaper.
    Pinned by tests/test_retention.py (the guard) and
    tests/test_media_intents.py (a stale `ready` photograph survives the
    intent endpoint's reap; a stale `pending_upload` row does not).

Opportunistic, not scheduled — deliberately. Each customer calls purge_stale
at the top of the endpoint that writes its table, so the purge rides a
transaction that already exists and needs no worker, cron, or Render
service. The trade, recorded rather than hidden: rows linger on an idle
deployment until the next request arrives, so no verify_schema.py assertion
can count them (it would flap on an idle database for a legitimate reason),
and the privacy copy says the record is cleared when the next link is
requested, not "within an hour". Revisit only if a customer arrives whose
table is written far more often than its reaping endpoint is called.

Since CK-58 this module is also the home of REMOVED_BIN — the contributor's
retrieval window for a removed photograph — because retention is its
subject, and because the two readers of that number (the read rule in
api/media.py and the sweep, CK-59, in the worker) sit on opposite sides of
an import boundary the worker must not cross. It is a constant beside the
mechanism, not an input to it: see its comment below.

DATA-HANDLING: this module deletes personal data and must never log, echo,
or count-by-value what it removes. A row count is the only thing that leaves
purge_stale.
"""

from datetime import datetime, timedelta
from typing import Sequence

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

# One hour past expiry. Bounded BELOW by auth.RATE_WINDOW (15 minutes) — see
# the module docstring: shortening this past the window disables the rate
# limits silently. Deliberately not imported from auth (auth imports this
# module); the relation is pinned by test instead.
PURGE_GRACE = timedelta(hours=1)

# THE REMOVER'S RETRIEVAL WINDOW — one of the bin's TWO CLOCKS, and the
# one this constant is (bin record §6.1): a removed photograph stays visible
# for this long after `removed_at`, to whoever's bin it is in — its
# UPLOADER when the uploader removed it (CK-63; two-bins record §3: a
# photograph is in the bin of whoever removed it, and
# `media.removed_by_person_id` says who), the HOST when someone other than
# the uploader removed or declined it (the gathering's bin, which the host
# reads since CK-66), and a row with no recorded remover is shown to
# nobody — and to nobody else at any point. The window is the same length for both bins
# (two-bins §1.5). The OTHER clock is the storage a removed row occupies, which
# runs until the photograph is destroyed and carries no window at all —
# which is why `keeping.account_bin_count` has no `removed_at` term and
# must never grow one: a windowed count would hide the older rows that
# still consume the allowance (no route reads it since CK-65 — the
# refusal's bin clause is retired — and its next reader, a sweep-gated
# keeper surface, needs the same rule). At this window the sweep (CK-59,
# on since 2026-10-19) marks a removed photograph for destruction, so the
# two clocks coincide. CK-54 built the destruction they both reach.
#
# ONE NUMBER, FOUR READERS (CK-58; bin record §6 — the CK-34 discipline of
# two mechanisms on one constant). `api/media.py::_visible_media` reads it
# as the window in which the uploader can still see, and so retrieve, a
# removed photograph; the bin sweep (CK-59, in the worker) reads it as the
# age at which a removed photograph is marked for destruction; since CK-102
# the chat's hold and the message sweep read it the same two ways. Those are
# two clocks that must show one number — a bin a person can still see into
# after the sweep has emptied it, or one emptied before they could, is the
# defect — and a second copy of the number is how they drift, arriving
# through the back door (grep for the literal: this must stay its only
# definition). It lives HERE, not in the router, because the worker must
# not import the API layer, and retention is its subject. It is NOT a
# purge_stale input: the sweep destroys through the marking statement
# (services/destruction.py::mark_for_destruction, since CK-59), never through a purge, and
# a removed photograph is content, not an ephemeral row.
REMOVED_BIN = timedelta(days=30)

# Tables whose EVERY row is ephemeral: a short-lived secret or request that
# has nothing to say once its expiry is past. These may be purged by age
# alone. Any table not named here — every content table, `media` first
# among them — must pass a `where` criterion that names its ephemeral rows,
# because "older than the grace" is not a property that distinguishes an
# abandoned upload intent from a published photograph. Add a table here
# only when it is true of every row it will ever hold.
EPHEMERAL_TABLES = frozenset(
    {
        "magic_link_tokens",
        "email_change_requests",
        "webauthn_challenges",
        "gathering_invitations_pending",
        # CK-75 — the group's three (joining-a-group record §2): an emailed
        # invitation to a group (keyed off `expires_at`, the CK-25 shape), the
        # group's link (keyed off `expires_at` — the row carries no token, and
        # an expired or replaced link has nothing left to say), and a join
        # request (keyed off `decided_at`: an OPEN request has none and never
        # expires, so the age test — `NULL < x` is NULL — never selects it;
        # a decided one is stamped, never deleted by any endpoint, keeps
        # counting toward the per-group rate limit until the grace is past,
        # and goes an hour after the decision). Each table is reaped at the
        # top of the endpoints that write it.
        "group_invitations_pending",
        "group_links",
        "group_join_requests",
        # CK-109 — a deletion link (keyed off `expires_at`): a person's id, a
        # token's hash and three times. Its consumed row too: it names an
        # anonymized person and nothing else, and has nothing to say once a
        # second opening could no longer happen. Reaped at the top of
        # `POST /me/account-deletion`.
        "account_deletion_requests",
        # CK-111 — the first account's invitation (keyed off `expires_at`):
        # one address the operator typed and three times. Its spent row too:
        # it has nothing to say once its week is out. Reaped at the top of
        # `POST /auth/request-link`, the endpoint that reads it.
        "account_invitations",
    }
)


async def purge_stale(
    db: AsyncSession,
    model,
    column,
    now: datetime,
    *,
    grace: timedelta = PURGE_GRACE,
    where: Sequence = (),
) -> int:
    """Delete every `model` row whose `column` is older than `now - grace` —
    AND, for a model outside EPHEMERAL_TABLES, matching every clause in
    `where` (required there: see THE SECOND INVARIANT). Returns the row
    count — never the rows. The caller commits: the purge rides whatever
    transaction the calling endpoint already has open, and a request that
    fails afterwards simply leaves the reaping to the next one."""
    table = model.__tablename__
    if table not in EPHEMERAL_TABLES and not where:
        # Raised BEFORE any statement executes. A content table has rows
        # that are not ephemeral, and a purge with no criterion would take
        # them with the stale ones.
        raise ValueError(
            f"purge_stale refuses to purge {table!r} by age alone: it is not an "
            "ephemeral table, so a `where` criterion naming its ephemeral rows "
            "is required (a criterion-free purge would delete published content)"
        )
    statement = delete(model).where(column < now - grace)
    for clause in where:
        statement = statement.where(clause)
    result = await db.execute(statement)
    return result.rowcount

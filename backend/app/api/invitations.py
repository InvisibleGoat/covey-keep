"""Person-targeted invitations (CK-25) — the first multiplayer surface.

The shape: a host or co-host invites a DESTINATION (channel + destination — email
today, SMS when A2P registration unblocks it), which writes an ephemeral
pending row holding only the token's SHA-256 hash. The invitee opens the
link, signs in through the UNMODIFIED magic-link path — /auth/verify is the
one place a person, their accounts row, and their tos_acceptances row are
born, and any accept flow that creates a person itself would silently skip
the ToS record — and then the token is redeemed against the session:
acceptance consumes the pending row and creates the gathering_invitations
row for the real person, in one transaction. One token, redeemed
post-session; the invitation token never mints a session (whether it should
— the text-first flow's way of not demanding an email from someone you chose
to text — is a real question that belongs to the guest-claim phase, recorded
in the api-reference, not answered here).

The token is the credential, the CK-9 email-change precedent — and since
CK-101 an acceptance under another address asks first
(decisions/2026-10-23-joining-a-group-and-co-admins.md §3, AMENDED): the
invitee may sign in under a different address they own, so acceptance is not
bound to the invited address, but an emailed invitation opened by a
signed-in account whose address is not the one it was sent to writes nothing
— no token consumed, no row, no lock — and answers `other_address` with the
gathering's title alone, never the destination, until the same token comes
back with `confirm_other_address: true` (`AcceptBody`; `sent_to_caller`, the
one comparison, on the normalized address both sides store). Someone already
in — holding an invitation row on the gathering — lands with
`already_accepted` and nothing is spent. The dead statuses answer before the
check, as they always have, and an SMS destination has no address to
compare.

Rate limiting rides the request_link pattern: pending rows ARE the tally,
counted by created_at over auth.RATE_WINDOW per gathering and per inviter —
an invitation endpoint sends mail on demand and is a spam vector otherwise.
Which is why revocation and supersession STAMP revoked_at and force
expires_at to now, never delete: a deletable tally is a disabled rate limit
(the CK-24 lesson), and the reaper removes the row once its forced expiry is
PURGE_GRACE past. This table is purge_stale's fourth customer, reaped at the
top of the create endpoint.

Non-enumeration (the CK-5 rule): no endpoint here ever reveals whether the
invited destination already has an account — creation never looks the
destination up in people at all, the 201 is uniform, and the admin's list
shows only what the admin themselves typed plus the display names of people
who accepted (an account email is a credential and is never auto-exposed to
an organiser). Authorization is the gatherings posture: management is the
ORGANISERS' — the host or a co-host, the delegable set since CK-68
(`_gathering_for_organiser` / `may_administer`; co-hosts §4: "invite and
revoke invitations"), the host alone until then — 404-never-403,
byte-identical to a missing id. Acceptance widens reads only; it never
makes anyone an organiser.

requires_approval is deliberately NOT touched by this phase: the recorded
relaxation is a GROUP-TYPE rule (ON for TEAM/CONGREGATION-sourced invites,
OFF for HOUSEHOLD/CLUB) and this phase ships no group-targeted invitations,
so a person-targeted invite has no inviting context to default from. It
stays hard-coded True at creation; the trigger waits for group-targeted
invitations. (Overtaken at CK-41: the gate is resolved through a ladder and
creation writes nothing — api/gatherings.py; and since CK-76 a gathering in
a group reaches rung 3 through its home group. This paragraph stands as
CK-25's history.)

A GATHERING THAT BELONGS TO A GROUP IS MEMBERS ONLY (CK-76 — MEMBERS_ONLY
below): its members are invited by person-targeted rows that
services/groups.py writes at create and at join, never through this router,
and an emailed invitation to it is refused with a 409 before anything is
written or sent — UNLESS ITS OUTSIDE INVITATIONS ARE ON (CK-92;
decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md §5, §6):
then the create behaves as on a standalone gathering, and an acceptance
writes the row with `from_outside` true for a person who is not a member of
the group (false for a member, whose place row the same transaction
replaces). Both take the gathering's row lock first and read the setting
under it (api/gatherings.py::_lock_setting), so a turn-off and an
invitation or an acceptance on one gathering take turns. The destination is
still never looked up: whether the acceptor is an outsider is read from
THEIR membership row once they hold the token, never from the address. The
other routes here apply to it as to any gathering: the organisers read its
accepted list — every row's `from_outside` beside it since CK-92 — and the
pending list holds the live outside invitations.

DATA-HANDLING: `destination` is an address supplied by one person ABOUT
another — the invitee did not type it. The row is ephemeral (expires,
reaped), only the token hash is stored, and no destination is ever written
to an application log (console-mode email prints the full message to the
service log by design — that is the delivery channel, not logging).
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool, field_validator
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import RATE_WINDOW
from app.api.deps import AuthContext, get_auth_context, get_db, normalize_email
from app.api.gatherings import (
    _field_422,
    _gathering_for_organiser,
    _lock_setting,
    may_administer,
)
from app.api.groups import member_of
from app.brand import PRODUCT_NAME
from app.config import settings
from app.models import (
    Gathering,
    GatheringInvitation,
    GatheringInvitationPending,
    GatheringMemberPlace,
    InvitationChannel,
    Person,
)
from app.security import hash_token
from app.services.chat_timeline import hidden_now, note_shown_again
from app.services.email import send_email
from app.services.retention import purge_stale
from app.text import Text

router = APIRouter(prefix="", tags=["invitations"])

# Seven days, not the magic link's 15 minutes: an invitation is not an auth
# credential — redeeming it still requires signing in — and family invitees
# read email on family time. Must stay comfortably above auth.RATE_WINDOW:
# the reap-vs-tally arithmetic (services/retention.py) needs every row to
# outlive the window it was created in, and an expired row is TTL old.
INVITATION_TTL = timedelta(days=7)

# Counted over auth.RATE_WINDOW against pending rows by created_at — revoked
# and superseded rows included (they are stamped, never deleted, precisely so
# they keep counting). Per-gathering bounds mail about one gathering;
# per-inviter bounds one caller across all their gatherings.
MAX_INVITATIONS_PER_GATHERING = 10
MAX_INVITATIONS_PER_INVITER = 20

SMS_UNAVAILABLE_MESSAGE = (
    "text-message invitations aren't available yet — invite by email for now"
)

# The stable code on the one 409 of the create route (CK-76; the CK-30
# marker precedent — a code the screens switch on, never wording): a
# gathering that BELONGS TO a group reaches its group's members only, each
# by a row written at create or at join (services/groups.py), until sharing
# outside the group ships as a phase of its own
# (decisions/2026-10-23-joining-a-group-and-co-admins.md §9;
# decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md §5). So an
# emailed invitation to such a gathering is refused OUTRIGHT, before
# anything is written or sent — and NEVER by matching the destination
# against the members, which would say who holds an account (the CK-25
# non-enumeration rule): the refusal reads the gathering's one column and
# looks nothing up. Since CK-92 the refusal stands while the gathering's
# OUTSIDE INVITATIONS are off, read under its row lock, and names the
# setting; with them on the create behaves as on a standalone gathering.
MEMBERS_ONLY = "members_only"

# The stable code on the one 409 three create routes share since CK-77.2
# (this one, the group invitation and the group link): two identical
# requests at once make ONE row — the loser's INSERT ... ON CONFLICT writes
# nothing and the loser reads the row that holds — and in the vanishingly
# rare case where that row was withdrawn between the loser's two
# statements, there is nothing to answer with, so the loser says so and
# asks for another try. Never a 500.
WITHDRAWN_MEANWHILE = "withdrawn_meanwhile"


def _not_found() -> HTTPException:
    # One body for "does not exist" and "not yours to touch" — the existence
    # of an invitation is not public information (the gatherings posture).
    return HTTPException(404, "No such invitation.")


def _withdrawn_meanwhile(message: str) -> HTTPException:
    # The 409 the three create routes share (WITHDRAWN_MEANWHILE's comment):
    # the second of two requests at once found the row that held gone again
    # before it could answer with it. Imported by api/group_invitations.py
    # and api/group_links.py — one code, one shape.
    return HTTPException(409, detail={"code": WITHDRAWN_MEANWHILE, "message": message})


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # channel first: the destination validator reads it from info.data. Both
    # channels pass the SCHEMA — SMS is refused by the endpoint with a usable
    # 422 (not a 500, not silently treated as email): the column shape is
    # decided now so SMS ships without a migration, but its delivery is
    # blocked upstream (A2P → name gate).
    channel: InvitationChannel
    destination: Text

    @field_validator("destination")
    @classmethod
    def _normalize(cls, value: str, info) -> str:
        if info.data.get("channel") is InvitationChannel.EMAIL:
            # Stored normalized — trimmed and lowercased, the address rule
            # every other endpoint uses (E.164 is the SMS analogue, later).
            return normalize_email(value)
        return value.strip()


class TokenBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: Text


class AcceptBody(TokenBody):
    """The two acceptances' body (CK-101): the token, and the confirmation an
    acceptance under another address needs — a strict boolean, so `"true"`,
    `1` or `null` is a 422, never a yes. `extra="forbid"` is inherited; the
    previews and the group's link keep `TokenBody`, which refuses the field."""

    confirm_other_address: StrictBool = False


def sent_to_caller(row, caller_email: Optional[str]) -> bool:
    """Whether an invitation was sent to the signed-in account's own address
    (CK-101): an EMAIL row whose stored destination — normalized at create —
    is the caller's address normalized the same way. Anything else is not:
    an SMS row, an account with no address, an address the rule refuses."""
    if row.channel is not InvitationChannel.EMAIL or caller_email is None:
        return False
    try:
        return normalize_email(caller_email) == row.destination
    except ValueError:
        return False


def _pending_body(row: GatheringInvitationPending) -> dict:
    return {
        "id": str(row.id),
        "channel": row.channel.value,
        "destination": row.destination,
        "created_at": row.created_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
    }


async def _resolve_token(
    db: AsyncSession, token: str, now: datetime
) -> tuple[str, Optional[GatheringInvitationPending]]:
    """Resolve a raw invitation token to (status, row). Statuses: valid,
    expired, used, revoked, invalid. Revoked outranks expired — a superseded
    row has BOTH stamps' semantics (revoked_at set, expires_at forced), and
    "withdrawn or replaced" is the truthful message for it."""
    supplied_hash = hash_token(token)
    row = (
        await db.execute(
            select(GatheringInvitationPending).where(
                GatheringInvitationPending.token_hash == supplied_hash
            )
        )
    ).scalar_one_or_none()
    if row is None or not secrets.compare_digest(supplied_hash, row.token_hash):
        return "invalid", None
    return _token_status(row, now), row


def _token_status(row: GatheringInvitationPending, now: datetime) -> str:
    """A found row's status, in `_resolve_token`'s precedence: revoked, then
    used, then expired, else valid."""
    if row.revoked_at is not None:
        return "revoked"
    if row.consumed_at is not None:
        return "used"
    if row.expires_at <= now:
        return "expired"
    return "valid"


async def _consume_pending(
    db: AsyncSession, pending_id: UUID, now: datetime, *, unexpired: bool = True
) -> bool:
    """THE CONSUME — one guarded UPDATE whose rowcount decides (CK-77.2's
    shape; every acceptance since CK-107). A second acceptance of the same
    link waits on this row's lock and then finds it spent, and an acceptance
    a revoke beat finds no row to stamp — so a token is spent once, and
    never both spent and withdrawn (the table's CHECK). Never an assignment
    on a row read earlier: two requests at once would both see it unspent.
    `unexpired=False` is the backstop's fresh consume, which spends a link
    whose acceptance already landed, as it always has."""
    conditions = [
        GatheringInvitationPending.id == pending_id,
        GatheringInvitationPending.consumed_at.is_(None),
        GatheringInvitationPending.revoked_at.is_(None),
    ]
    if unexpired:
        conditions.append(GatheringInvitationPending.expires_at > now)
    consumed = await db.execute(
        update(GatheringInvitationPending)
        .where(*conditions)
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    return consumed.rowcount > 0


async def _spent_answer(
    db: AsyncSession, pending_id: UUID, gathering_id: UUID, person_id: UUID, now: datetime
) -> dict:
    """What a consume that found nothing says: the row read again under its
    own status — `revoked`, `expired`, or `used`, which is `already_accepted`
    where the caller holds an invitation row (a double tap)."""
    fresh = (
        await db.execute(
            select(GatheringInvitationPending)
            .where(GatheringInvitationPending.id == pending_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    status = _token_status(fresh, now)
    if status == "used" and await _holds_invitation_row(db, gathering_id, person_id):
        return {"status": "already_accepted", "gathering_id": str(gathering_id)}
    return {"status": status, "gathering_id": None}


@router.post("/gatherings/{gathering_id}/invitations", status_code=201)
async def create_invitation(
    gathering_id: UUID,
    body: InvitationCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    gathering = await _gathering_for_organiser(db, ctx, gathering_id)
    now = datetime.now(timezone.utc)

    if gathering.owning_group_id is not None:
        # MEMBERS ONLY (CK-76) WHILE ITS OUTSIDE INVITATIONS ARE OFF (CK-92):
        # a group's gathering reaches the group's members by rows. The
        # gathering's row lock is taken first and the setting read under it
        # — never off the row the loader fetched, which a turn-off committed
        # since would have made stale — and held to the commit below, so a
        # turn-off waits for this invitation and then revokes it. Off is
        # refused first — before the channel check, the reap, the tallies,
        # the supersession and the send — with a 409 carrying the stable
        # code, so nothing is written or sent and the destination is never
        # looked up (the constant's comment). On, the rest is a standalone
        # gathering's create, unchanged.
        if await _lock_setting(db, gathering.id) is None:
            raise HTTPException(
                409,
                detail={
                    "code": MEMBERS_ONLY,
                    "message": (
                        "this gathering belongs to a group and reaches the group's "
                        "members only — invite someone by adding them to the group, "
                        "or turn on inviting people outside the group"
                    ),
                },
            )

    if body.channel is InvitationChannel.SMS:
        # Accepted by the schema, refused by the endpoint — a clear field-level
        # 422, never a 500 and never silently treated as email.
        raise _field_422("channel", SMS_UNAVAILABLE_MESSAGE)

    # Reap pending rows more than PURGE_GRACE past expiry (CK-24 mechanism,
    # fourth customer): a row here is an address supplied by one person about
    # another and must not outlive its purpose. Keyed off expires_at, NEVER
    # consumed_at — the counts below tally every row created in the window.
    await purge_stale(
        db, GatheringInvitationPending, GatheringInvitationPending.expires_at, now
    )

    window_start = now - RATE_WINDOW
    gathering_count = await db.scalar(
        select(func.count())
        .select_from(GatheringInvitationPending)
        .where(
            GatheringInvitationPending.gathering_id == gathering.id,
            GatheringInvitationPending.created_at > window_start,
        )
    )
    inviter_count = await db.scalar(
        select(func.count())
        .select_from(GatheringInvitationPending)
        .where(
            GatheringInvitationPending.invited_by_person_id == ctx.person.id,
            GatheringInvitationPending.created_at > window_start,
        )
    )
    if (
        gathering_count >= MAX_INVITATIONS_PER_GATHERING
        or inviter_count >= MAX_INVITATIONS_PER_INVITER
    ):
        raise HTTPException(429, "Too many invitations just now. Try again later.")

    # A fresh invite to the same destination supersedes the outstanding one:
    # stamp revoked (frees the one-live-invite slot the partial unique index
    # enforces) and force expiry (puts it on the reaper's schedule). The row
    # REMAINS for the rate tally above — deleting it would let a caller
    # supersede their way past the limit (the CK-24 lesson).
    await db.execute(
        update(GatheringInvitationPending)
        .where(
            GatheringInvitationPending.gathering_id == gathering.id,
            GatheringInvitationPending.channel == body.channel,
            GatheringInvitationPending.destination == body.destination,
            GatheringInvitationPending.consumed_at.is_(None),
            GatheringInvitationPending.revoked_at.is_(None),
        )
        .values(revoked_at=now, expires_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    # TWO REQUESTS AT ONCE GET ONE ANSWER (CK-77.2). Under READ COMMITTED
    # each request's supersession sees only what was committed when it ran,
    # so two invites to one destination at once each supersede nothing new
    # and then insert beside each other — the second used to violate the
    # live-destination partial unique at its commit, a 500 (before its
    # send). The insert is an INSERT … ON CONFLICT on that unique: a conflict
    # writes nothing, the loser answers with the pending row that holds —
    # one row — and SENDS NOTHING: its token was never stored, and mailing
    # it would send a dead link. One email in all. Nothing here is caught
    # and nothing rolls back.
    row = (
        await db.execute(
            pg_insert(GatheringInvitationPending)
            .values(
                gathering_id=gathering.id,
                channel=body.channel,
                destination=body.destination,
                token_hash=hash_token(raw_token),
                expires_at=now + INVITATION_TTL,
                invited_by_person_id=ctx.person.id,
            )
            .on_conflict_do_nothing(
                index_elements=["gathering_id", "channel", "destination"],
                index_where=and_(
                    GatheringInvitationPending.consumed_at.is_(None),
                    GatheringInvitationPending.revoked_at.is_(None),
                ),
            )
            .returning(GatheringInvitationPending)
        )
    ).scalar_one_or_none()
    if row is None:
        row = await db.scalar(
            select(GatheringInvitationPending).where(
                GatheringInvitationPending.gathering_id == gathering.id,
                GatheringInvitationPending.channel == body.channel,
                GatheringInvitationPending.destination == body.destination,
                GatheringInvitationPending.consumed_at.is_(None),
                GatheringInvitationPending.revoked_at.is_(None),
            )
        )
        if row is None:
            # The row that won was withdrawn or accepted between the two
            # statements above (vanishingly rare): nothing to answer with,
            # nothing to send, never a 500.
            raise _withdrawn_meanwhile(
                "the outstanding invitation to that address changed just now — try again"
            )
        await db.commit()
        return _pending_body(row)
    # Commit before the send, the request_link precedent: the pending record
    # exists whether or not delivery works.
    await db.commit()

    # The link targets the FRONTEND acceptance screen with the token in the
    # URL fragment (never the query string — fragments don't reach servers,
    # access logs, or Referer): the frontend must hold the token across the
    # sign-in round trip, so the API never needs to see the raw token in a URL.
    link = f"{settings.app_base_url}/invitations/accept#token={raw_token}"
    await send_email(
        to=body.destination,
        subject=f"You're invited to {gathering.title} on {PRODUCT_NAME}",
        body=(
            f"{ctx.person.display_name} invited you to \"{gathering.title}\" "
            f"on {PRODUCT_NAME}.\n\n"
            f"Open the invitation: {link}\n\n"
            "This invitation expires in 7 days. If you weren't expecting it, "
            "you can ignore this email."
        ),
    )
    return _pending_body(row)


@router.get("/gatherings/{gathering_id}/invitations")
async def list_invitations(
    gathering_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The organisers' — the host or a co-host (CK-68) — and never an
    invitee's: an invitee sees the gathering, never its invitation roster
    (who else was invited is not theirs to read, and a pending destination
    is a third party's address). `pending` shows live rows,
    expired-but-unconsumed included (an organiser needs the expiry to know
    when to re-invite); `accepted` shows display names ONLY — an account
    email is a credential and is never auto-exposed to an organiser — beside
    the invitation id, which is the handle api/co_hosts.py takes to make an
    accepted invitee a co-host."""
    gathering = await _gathering_for_organiser(db, ctx, gathering_id)
    pending = (
        await db.scalars(
            select(GatheringInvitationPending)
            .where(
                GatheringInvitationPending.gathering_id == gathering.id,
                GatheringInvitationPending.consumed_at.is_(None),
                GatheringInvitationPending.revoked_at.is_(None),
            )
            .order_by(
                GatheringInvitationPending.created_at,
                GatheringInvitationPending.id,
            )
        )
    ).all()
    accepted = (
        await db.execute(
            select(GatheringInvitation, Person.display_name)
            .join(Person, Person.id == GatheringInvitation.person_id)
            .where(GatheringInvitation.gathering_id == gathering.id)
            .order_by(GatheringInvitation.created_at, GatheringInvitation.id)
        )
    ).all()
    return {
        "pending": [_pending_body(row) for row in pending],
        "accepted": [
            {
                "id": str(invitation.id),
                "display_name": display_name,
                "accepted_at": invitation.created_at.isoformat(),
                # Whether they came from outside the group (CK-92): true on
                # exactly the rows turning outside invitations off removes.
                "from_outside": invitation.from_outside,
            }
            for invitation, display_name in accepted
        ],
    }


@router.delete("/invitations/pending/{invitation_id}", status_code=204)
async def revoke_invitation(
    invitation_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke an unaccepted invitation — the old link stops working. The row
    is stamped, never deleted (it keeps feeding the rate tally; the reaper
    removes it an hour after the forced expiry). Idempotent: revoking an
    already-revoked invitation is a 204. A consumed invitation is not pending
    and gets the same 404 as a missing or foreign id.

    THE STAMP IS ONE GUARDED UPDATE (CK-107): an acceptance that lands first
    leaves no row to stamp, and the revoke answers the 404 a consumed
    invitation draws — never a row both spent and withdrawn, which the
    table's CHECK refused as a 500; a second revoke at once finds the first's
    stamp and answers 204, keeping the first's instant."""
    now = datetime.now(timezone.utc)
    row = await db.get(GatheringInvitationPending, invitation_id)
    if row is None or row.consumed_at is not None:
        raise _not_found()
    gathering = await db.get(Gathering, row.gathering_id)
    # The organisers' act (CK-68 — revoking is delegable, co-hosts §4).
    if gathering is None or not await may_administer(db, gathering, ctx):
        raise _not_found()
    if row.revoked_at is not None:
        return
    stamped = await db.execute(
        update(GatheringInvitationPending)
        .where(
            GatheringInvitationPending.id == invitation_id,
            GatheringInvitationPending.consumed_at.is_(None),
            GatheringInvitationPending.revoked_at.is_(None),
        )
        .values(
            revoked_at=now,
            expires_at=func.least(GatheringInvitationPending.expires_at, now),
        )
        .execution_options(synchronize_session=False)
    )
    if stamped.rowcount == 0:
        fresh = (
            await db.execute(
                select(GatheringInvitationPending.consumed_at).where(
                    GatheringInvitationPending.id == invitation_id
                )
            )
        ).scalar_one_or_none()
        if fresh is not None:
            raise _not_found()
        return
    await db.commit()


@router.post("/invitations/preview")
async def preview_invitation(
    body: TokenBody, db: AsyncSession = Depends(get_db)
) -> dict:
    """UNAUTHENTICATED, deliberately: the acceptance screen must render its
    distinguished states (and the gathering's title, as context worth signing
    in for) BEFORE pushing someone through the magic-link round trip — an
    expired invite discovered only after signing in is a wasted sign-in. The
    token is the authorization; it discloses the title only to whoever holds
    the link, which is exactly what the invitation email already did. Reveals
    nothing about any account, and a POST so the token stays out of access
    logs (the emailed link carries it in the URL fragment for the same
    reason)."""
    now = datetime.now(timezone.utc)
    status, row = await _resolve_token(db, body.token, now)
    title = None
    if status == "valid" and row is not None:
        gathering = await db.get(Gathering, row.gathering_id)
        if gathering is None:
            status = "invalid"
        else:
            title = gathering.title
    return {"status": status, "gathering_title": title}


@router.post("/invitations/accept")
async def accept_invitation(
    body: AcceptBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Redeem an invitation token against the CALLER'S session — the step
    that turns a pending destination into a person-targeted
    gathering_invitations row, in one transaction with the token's
    consumption. Auth required: the person already exists here (created, if
    new, by /auth/verify with their ToS acceptance — never by this endpoint).

    A flow endpoint, not CRUD: every resolvable outcome is a 200 with a
    status — accepted | already_accepted | expired | used | revoked | invalid
    — because expired-and-friends are results the screen renders, not errors
    (the CK-9 /email-change precedent). Idempotent: re-accepting yields
    already_accepted with the gathering id, never a 500 — the partial unique
    index on (gathering, person) is checked first and backstopped.

    Since CK-101 one more status, `other_address`: an emailed invitation the
    caller's address does not match, with no `confirm_other_address`, writes
    nothing and answers `{"status": "other_address", "gathering_id": null,
    "gathering_title"}` — never the destination — or `already_accepted` where
    the caller already holds an invitation row on the gathering. The check
    runs after the dead statuses and before anything is written or locked,
    the group's-gathering path included."""
    now = datetime.now(timezone.utc)
    status, row = await _resolve_token(db, body.token, now)

    if status == "used" and row is not None:
        # Consumed — by this person (a re-click: idempotent success pointing
        # back at the gathering) or by someone else (the token is spent).
        existing = await db.scalar(
            select(GatheringInvitation.id).where(
                GatheringInvitation.gathering_id == row.gathering_id,
                GatheringInvitation.person_id == ctx.person.id,
            )
        )
        if existing is not None:
            return {"status": "already_accepted", "gathering_id": str(row.gathering_id)}
        return {"status": "used", "gathering_id": None}
    if status != "valid" or row is None:
        return {"status": status, "gathering_id": None}

    # Plain values, captured BEFORE the write (CK-77.1): a rollback expires
    # every object this session holds — `row` and `ctx.person` included,
    # `expire_on_commit=False` notwithstanding — and reading an expired
    # object on an async session raises MissingGreenlet, its id included.
    # The backstop below reads these and nothing loaded.
    pending_id, gathering_id, person_id = row.id, row.gathering_id, ctx.person.id
    invited_by_person_id = row.invited_by_person_id

    # THE ASKING (CK-101): sent to another address and not confirmed — write
    # nothing, spend nothing, lock nothing, and say so.
    if not body.confirm_other_address and not sent_to_caller(row, ctx.person.email):
        if await _holds_invitation_row(db, gathering_id, person_id):
            return {"status": "already_accepted", "gathering_id": str(gathering_id)}
        title = await db.scalar(select(Gathering.title).where(Gathering.id == gathering_id))
        if title is None:
            return {"status": "invalid", "gathering_id": None}
        return {"status": "other_address", "gathering_id": None, "gathering_title": title}

    return await redeem_gathering_invitation(
        db,
        pending_id=pending_id,
        gathering_id=gathering_id,
        person_id=person_id,
        invited_by_person_id=invited_by_person_id,
        now=now,
    )


async def redeem_gathering_invitation(
    db: AsyncSession,
    *,
    pending_id: UUID,
    gathering_id: UUID,
    person_id: UUID,
    invited_by_person_id: Optional[UUID],
    now: datetime,
) -> dict:
    """THE ACCEPTANCE ITSELF, one copy for its two ways in: the emailed link
    (above) and the invitation waiting on Groups (api/my_invitations.py). The
    caller has already found the row live and theirs to accept; a group's
    gathering goes through its own path, under its row lock."""
    group_id = await db.scalar(
        select(Gathering.owning_group_id).where(Gathering.id == gathering_id)
    )
    if group_id is not None:
        return await _accept_into_group_gathering(
            db,
            pending_id=pending_id,
            gathering_id=gathering_id,
            group_id=group_id,
            person_id=person_id,
            invited_by_person_id=invited_by_person_id,
            now=now,
        )

    if not await _consume_pending(db, pending_id, now):
        return await _spent_answer(db, pending_id, gathering_id, person_id, now)
    existing = await db.scalar(
        select(GatheringInvitation.id).where(
            GatheringInvitation.gathering_id == gathering_id,
            GatheringInvitation.person_id == person_id,
        )
    )
    if existing is None:
        db.add(
            GatheringInvitation(
                gathering_id=gathering_id,
                person_id=person_id,
                invited_by_person_id=invited_by_person_id,
            )
        )
    try:
        await db.commit()
    except IntegrityError:
        # Two accepts for the same (gathering, person) racing: the partial
        # unique index held, so the invitation row exists — consume the token
        # in a fresh transaction and report the idempotent outcome. The
        # pending row is consumed by its captured id, through the guarded
        # UPDATE (CK-107); nothing loaded before the rollback is read.
        await db.rollback()
        if await _consume_pending(db, pending_id, datetime.now(timezone.utc), unexpired=False):
            await db.commit()
        return {"status": "already_accepted", "gathering_id": str(gathering_id)}
    return {
        "status": "already_accepted" if existing is not None else "accepted",
        "gathering_id": str(gathering_id),
    }


async def _accept_into_group_gathering(
    db: AsyncSession,
    *,
    pending_id: UUID,
    gathering_id: UUID,
    group_id: UUID,
    person_id: UUID,
    invited_by_person_id: Optional[UUID],
    now: datetime,
) -> dict:
    """An emailed invitation to a GROUP'S gathering, accepted (CK-92) — every
    statement on plain values captured before any write (CK-77.1).

    THE GATHERING'S ROW LOCK FIRST, the setting read under it: OFF answers
    `revoked` and writes nothing — a turn-off revokes every live invitation,
    and one this acceptance waited for has just done so. ON: the token is
    consumed by a guarded UPDATE (CK-77.2's shape — a revoke or a second
    acceptance that won is a rowcount of 0, re-read and answered by its own
    status); then the caller's membership ROW decides what the row says —
    never the address, which is never looked up:
      * not a member and holding no place on the gathering — an invitation
        row with `from_outside` TRUE, which a turn-off removes and joining
        the group clears;
      * a member already invited — `already_accepted`, no second row;
      * a member shared with or left out — the place row DELETED and an
        invitation row written with `from_outside` false, in this one
        transaction, so a person holds one place (moving a member TO
        invited is never refused — the places route's own rule).
    A FORMER MEMBER STILL HOLDING A PLACE ROW is not an outsider (CK-92.1;
    Steven, 2026-11-10): the row is deleted all the same, so one place per
    person holds, and the invitation row is written with `from_outside`
    false, so a turn-off leaves them alone. The record's outsider is someone
    the setting let in; a former member with a place was in the gathering's
    audience before the setting existed — the group's rule put them there,
    and leaving the group changed none of their places (the archive record
    §6.1) — and every writer of a place row writes it for a member. The
    delete's rowcount is the fact: read under the gathering's lock, which
    every other writer of a place row on a group's gathering takes too
    (the places route since CK-92.1). The insert is ON
    CONFLICT DO NOTHING on the (gathering, person) partial unique: a row a
    concurrent join wrote first is a member's row, and stands."""
    if await _lock_setting(db, gathering_id) is None:
        return {"status": "revoked", "gathering_id": None}
    if not await _consume_pending(db, pending_id, now):
        return await _spent_answer(db, pending_id, gathering_id, person_id, now)
    if await _holds_invitation_row(db, gathering_id, person_id):
        await db.commit()
        return {"status": "already_accepted", "gathering_id": str(gathering_id)}
    member = await db.scalar(select(member_of(person_id, group_id)))
    was_hidden = await hidden_now(db, gathering_id)
    had_place = (
        await db.execute(
            delete(GatheringMemberPlace).where(
                GatheringMemberPlace.gathering_id == gathering_id,
                GatheringMemberPlace.person_id == person_id,
            )
        )
    ).rowcount > 0
    await db.execute(
        pg_insert(GatheringInvitation)
        .values(
            gathering_id=gathering_id,
            person_id=person_id,
            invited_by_person_id=invited_by_person_id,
            from_outside=not member and not had_place,
        )
        .on_conflict_do_nothing(
            index_elements=["gathering_id", "person_id"],
            index_where=GatheringInvitation.person_id.is_not(None),
        )
    )
    await note_shown_again(db, gathering_id, was_hidden)
    await db.commit()
    return {"status": "accepted", "gathering_id": str(gathering_id)}


async def _holds_invitation_row(db: AsyncSession, gathering_id: UUID, person_id: UUID) -> bool:
    return (
        await db.scalar(
            select(GatheringInvitation.id).where(
                GatheringInvitation.gathering_id == gathering_id,
                GatheringInvitation.person_id == person_id,
            )
        )
    ) is not None

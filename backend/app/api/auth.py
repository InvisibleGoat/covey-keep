import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    SESSION_ABSOLUTE_CAP,
    SESSION_TTL,
    AuthContext,
    TOS_VERSION,
    client_ip,
    get_auth_context_before_terms,
    get_db,
    normalize_email,
    newest_acceptance,
)
from app.brand import PRODUCT_NAME
from app.config import settings
from app.api.billing import BILLING_UNAVAILABLE
from app.models import (
    Account,
    AccountDeletionRequest,
    AccountInvitation,
    AccountKind,
    AlertDevice,
    EmailChangeRequest,
    GatheringInvitationPending,
    GroupInvitationPending,
    GroupLink,
    InvitationChannel,
    MagicLinkToken,
    Person,
    Session,
    TosAcceptance,
)
from app.security import encode_session_jwt, hash_token, sign_in_code_hash
from app.services import account_deletion, billing, code_limit
from app.services.alert_devices import end_devices
from app.services.email import is_reserved_address, send_email
from app.services.group_links import VALID, link_status, remember_opening, resolve_link_token
from app.services.retention import purge_stale
from app.text import Text

router = APIRouter(prefix="/auth", tags=["auth"])

TOKEN_TTL = timedelta(minutes=15)
RATE_WINDOW = timedelta(minutes=15)
MAX_REQUESTS_PER_EMAIL = 5
# Defence-in-depth only. Behind the proxy the client identity comes from
# X-Forwarded-For, whose leftmost value a caller can rotate at will — so this
# cap is evadable and must never be treated as the load-bearing limit.
# MAX_REQUESTS_PER_EMAIL above is what actually protects an account.
MAX_REQUESTS_PER_IP = 20
# Tries at one sign-in code (CK-115; Q1 (a)): five, a right one included. Past
# them the code is dead and the link in the same email still works. The day's
# limit for an address, across its emails, is services/code_limit.py's.
MAX_CODE_ATTEMPTS = 5
# TOS_VERSION — the terms the sign-in form presents today, 12 since CK-119.2 (11 at CK-119, 10 at CK-116, 9 at CK-115, 8
# since CK-114), the published Terms of Service and Privacy Policy — lives in
# app/api/deps.py, whose gate reads it, and is imported above. Verify records
# it for a new account, and for an existing one whose link carried a newer
# version than its newest acceptance (CK-112).

# The /auth/request-link success body, with ONE key added to it (CK-115):
# `request_id`, the id of the record this request made. It is the one thing
# that may vary, because it varies for everyone — every 202 carries a fresh
# one, whether or not the email is known, invited or refused — so it says
# nothing about the address; it ties the emailed code to the browser that
# asked, since knowing an address is then not enough to try codes against
# someone else's email. Everything else is identical for every address, and
# it must NEVER gain a send-status field — failure would then uniquely mean
# "this address exists", an enumeration oracle. Pinned by test
# (transactional-email standard v1.0.0).
REQUEST_LINK_RESPONSE = {
    "detail": "If that address can receive email, a sign-in link is on its way."
}

# Missing, expired, already-consumed, and consent-less tokens are deliberately
# indistinguishable — one uniform error redirect into the frontend callback.
# Since CK-100 so is a token for a new address whose invitation has gone.
_ERROR_FRAGMENT = "error=invalid_link"

# The sign-in email (CK-115; the words Steven approved on 2026-12-22): one
# subject and one body for everyone who may sign in. The code is on the first
# line, where a phone's notification shows it, six digits with no space so a
# phone can offer to fill it in — and never in the subject.
def _sign_in_email(code: str, link: str) -> dict[str, str]:
    return {
        "subject": f"Your {PRODUCT_NAME} sign-in code",
        "body": (
            f"Your {PRODUCT_NAME} sign-in code is {code}\n\n"
            "Type it on the page where you asked to sign in. Or open this link:\n\n"
            f"{link}\n\n"
            "The code and the link work for 15 minutes, and only one of them works, once. "
            f"Don't give the code to anyone. {PRODUCT_NAME} will never ask you for it. "
            "If you didn't ask to sign in, you can ignore this email."
        ),
    }


# The note an address with neither an account nor a live invitation is sent in
# place of a link (CK-100, THE WORDS, approved by Steven 2026-11-19). It carries
# no link and no token. The product's name comes from app/brand.py. Its first
# paragraph took the words Steven approved on 2026-12-03 at CK-111 (decision
# 8, WON 1.382.0); the subject and the second paragraph are unchanged.
INVITE_ONLY_SUBJECT = f"{PRODUCT_NAME} is open by invitation"
INVITE_ONLY_BODY = (
    f"Someone asked for a {PRODUCT_NAME} sign-in link for this address. "
    f"{PRODUCT_NAME} is open only to people who've been invited, and there's no "
    "invitation for this address.\n\n"
    "If you were expecting to join, ask the person who invited you to send the "
    "invitation to this address. If you didn't ask for this, you can ignore "
    "this email."
)


def _live_invitation(email: str, now: datetime):
    """SIGN-UP BY INVITATION (CK-100; the private-alpha record §1, condition
    3): true when the address holds a LIVE emailed invitation — to a gathering
    or to a group — and only then. Live is what every acceptance path reads:
    channel EMAIL, not consumed, not revoked, not past its expiry, matched on
    the normalized address (both tables store `destination` through
    normalize_email, as `body.email` and the token row's address are). Every
    product revocation also forces `expires_at` to now; revoked_at is read
    here all the same, so the check never rests on that habit. One SQL
    expression, asked at request-link and again at verify.

    Since CK-111 a third kind: the FIRST ACCOUNT'S INVITATION
    (`account_invitations`, written by scripts/invite_first_account.py alone;
    Steven's Q1, (a)), live while not spent and not run out — it has no
    channel and no revocation. The group's link is NOT here: it is an
    invitation to no address, and it admits through the sign-in record
    instead (`magic_link_tokens.group_link_id`, asked again at verify)."""
    return or_(
        exists().where(
            GatheringInvitationPending.channel == InvitationChannel.EMAIL,
            GatheringInvitationPending.destination == email,
            GatheringInvitationPending.consumed_at.is_(None),
            GatheringInvitationPending.revoked_at.is_(None),
            GatheringInvitationPending.expires_at > now,
        ),
        exists().where(
            GroupInvitationPending.channel == InvitationChannel.EMAIL,
            GroupInvitationPending.destination == email,
            GroupInvitationPending.consumed_at.is_(None),
            GroupInvitationPending.revoked_at.is_(None),
            GroupInvitationPending.expires_at > now,
        ),
        exists().where(
            AccountInvitation.destination == email,
            AccountInvitation.consumed_at.is_(None),
            AccountInvitation.expires_at > now,
        ),
    )


async def _link_still_live(db: AsyncSession, group_link_id, now: datetime) -> bool:
    """Verify's second asking for an address a group's link admitted
    (CK-111): the link the sign-in record names is still live by the link
    routes' own test. No link named, or one the reaper took (SET NULL), is
    no admission."""
    if group_link_id is None:
        return False
    return link_status(await db.get(GroupLink, group_link_id), now) == VALID


def _callback_redirect(fragment: str) -> RedirectResponse:
    # The payload rides the URL FRAGMENT, never the query string: fragments are
    # not sent to servers, do not land in access logs, and are not leaked in
    # Referer (decisions/2026-08-20-browser-session-storage.md).
    return RedirectResponse(
        f"{settings.app_base_url}/auth/callback#{fragment}", status_code=302
    )


async def mint_session(
    db: AsyncSession, person: Person, request: Request, now: datetime
) -> str:
    """Create the sessions row and mint its bearer JWT — the ONE place a
    session is born. Magic-link verify and passkey sign-in (CK-10) both call
    this, so the two credentials cannot drift: same TTL, same absolute cap,
    same JWT shape. The caller commits.

    The JWT's exp is the ABSOLUTE cap, not the row's expires_at: the window
    slides (deps.py pushes the row forward on use), and a bearer token that
    died at the first 90-day mark would silently undo the slide. The row is
    what actually gates every request — the JWT alone is never sufficient —
    so exp only needs to bound the credential's outer life, and the cap is
    exactly that bound: one forced re-authentication a year.
    """
    session = Session(
        person_id=person.id,
        issued_at=now,
        expires_at=now + SESSION_TTL,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(session)
    await db.flush()
    return encode_session_jwt(
        person_id=str(person.id),
        session_id=str(session.id),
        expires_at=now + SESSION_ABSOLUTE_CAP,
        secret=settings.session_secret,
    )


# A group link's token is `<uuid>.<43 base64url characters>`, 80 characters;
# anything past 200 is no token, refused at its field (CK-111).
MAX_GROUP_LINK_TOKEN = 200


class RequestLinkBody(BaseModel):
    email: Text
    # Roadmap §2: ToS agreed by affirmative checkbox at signup. The form cannot
    # know whether the address is new (that would be enumeration), so consent is
    # collected on every request and recorded only at account creation.
    tos_accepted: bool
    tos_version: int
    # The group link the person arrived through, parked by the link's page
    # (CK-111; THE DESIGN B.6): read ONLY for an address with no account, no
    # live invitation and not reserved; a live link admits it. A bearer
    # credential: never stored (the sign-in record keeps the link's id),
    # never logged, never answered back. Optional: an old bundle sends none.
    group_link_token: Optional[Text] = Field(default=None, max_length=MAX_GROUP_LINK_TOKEN)

    @field_validator("email")
    @classmethod
    def _normalize(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("tos_accepted")
    @classmethod
    def _affirmative(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("the Terms of Service must be affirmatively accepted")
        return value

    @field_validator("tos_version")
    @classmethod
    def _known_version(cls, value: int) -> int:
        # Module global read at call time, not bound at class creation.
        if not 1 <= value <= TOS_VERSION:
            raise ValueError("unknown Terms of Service version")
        return value


@router.post("/request-link", status_code=202)
async def request_link(
    body: RequestLinkBody, request: Request, db: AsyncSession = Depends(get_db)
) -> dict:
    now = datetime.now(timezone.utc)
    window_start = now - RATE_WINDOW
    requester_ip = client_ip(request)

    # Reap magic-link rows more than PURGE_GRACE past expiry (CK-24) — the
    # address-plus-IP rows this phase exists to stop accumulating. Keyed off
    # expires_at, NEVER consumed_at, with PURGE_GRACE > RATE_WINDOW: the counts
    # below tally every row created inside the window whether or not it was
    # consumed or superseded — see services/retention.py for the arithmetic.
    await purge_stale(db, MagicLinkToken, MagicLinkToken.expires_at, now)
    # And the first account's invitation (CK-111), by its expiry, its spent
    # row too: an operator's typed address has nothing to say past its week.
    await purge_stale(db, AccountInvitation, AccountInvitation.expires_at, now)

    # Rate limit on request volume (in-DB counts), never on account existence —
    # a 429 reveals nothing about whether the address is known.
    email_count = await db.scalar(
        select(func.count())
        .select_from(MagicLinkToken)
        .where(MagicLinkToken.email == body.email, MagicLinkToken.created_at > window_start)
    )
    ip_count = 0
    if requester_ip is not None:
        ip_count = await db.scalar(
            select(func.count())
            .select_from(MagicLinkToken)
            .where(
                MagicLinkToken.requested_ip == requester_ip,
                MagicLinkToken.created_at > window_start,
            )
        )
    if email_count >= MAX_REQUESTS_PER_EMAIL or ip_count >= MAX_REQUESTS_PER_IP:
        raise HTTPException(429, "Too many sign-in link requests. Try again later.")

    # A new link supersedes any outstanding one for the same address.
    await db.execute(
        update(MagicLinkToken)
        .where(
            MagicLinkToken.email == body.email,
            MagicLinkToken.consumed_at.is_(None),
            MagicLinkToken.expires_at > now,
        )
        .values(expires_at=now)
    )

    # WHO MAY SIGN IN (CK-100): an address that holds an account signs in as
    # before; an address with no account is sent a link only if it holds a
    # live emailed invitation (_live_invitation) or is a reserved test address
    # (services/email.py::is_reserved_address — one function decides).
    # Everyone else is sent the invite-only note, never a link. One statement.
    has_person, invited = (
        await db.execute(
            select(exists().where(Person.email == body.email), _live_invitation(body.email, now))
        )
    ).one()
    may_sign_in = has_person or invited or is_reserved_address(body.email)

    # A GROUP'S LIVE LINK (CK-111; THE DESIGN B.6–B.7): it admits an address
    # admitted no other way, and since CK-119.2 it is read for every address
    # that carries one, so the sign-in remembers which group the person was on
    # their way to, whichever browser it finishes in. Live is the link routes' own test
    # (services/group_links.py). The token row records the LINK'S ID and
    # never the token, so verify can ask again whether that link still
    # works. A dead, forged or malformed token admits nothing — the note, as
    # for anyone else, and the same answer: never a refusal.
    group_link_id = None
    if body.group_link_token:
        status, link = await resolve_link_token(db, body.group_link_token, now)
        if status == VALID and link is not None:
            group_link_id = link.id
            may_sign_in = True

    # The row is written for EVERY request, a refused one included, so the
    # rate limits above count refused requests exactly as they count links:
    # a refused address cannot be asked about faster than a known one. A
    # refused request's token and code are never sent, and both would be
    # refused. The code (CK-115) is six digits, its zeros kept; the row's id is
    # made here because the code's stored hash is keyed over it.
    raw_token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(10**6):06d}"
    request_id = uuid4()
    db.add(
        MagicLinkToken(
            id=request_id,
            email=body.email,
            code_hash=sign_in_code_hash(request_id, code, settings.session_secret),
            token_hash=hash_token(raw_token),
            expires_at=now + TOKEN_TTL,
            requested_ip=requester_ip,
            tos_version=body.tos_version,
            group_link_id=group_link_id,
        )
    )
    # Commit before the send: the token record exists whether or not delivery works.
    await db.commit()

    if may_sign_in:
        link = f"{settings.api_base_url}/auth/verify?token={raw_token}"
        await send_email(to=body.email, **_sign_in_email(code, link))
    else:
        await send_email(to=body.email, subject=INVITE_ONLY_SUBJECT, body=INVITE_ONLY_BODY)
    # The SAME answer in every case — an account, an invitation, a live
    # group link, neither — and for a reserved address: the response says
    # nothing about which email went out (the no-enumeration rule above).
    # Its one varying key is the record's own id, there for everyone.
    return {**REQUEST_LINK_RESPONSE, "request_id": str(request_id)}


async def _redeem(
    db: AsyncSession,
    request: Request,
    now: datetime,
    *,
    record_id: UUID,
    email: str,
    tos_version: Optional[int],
    group_link_id: Optional[UUID],
) -> Optional[str]:
    """What happens once a sign-in request's link, or its code, has been
    matched (CK-115; `verify`'s own path until then): the record spent, newer
    terms recorded, a new account made for an address that may still have one,
    and the session. The ONE copy, called by both routes, so the link and the
    code cannot drift. The session's JWT, committed — or None, with nothing
    committed: the caller answers its own refusal, and the consume goes with
    the session's close. Takes plain values, never the row."""
    # CONSUME FIRST, BY A GUARDED UPDATE (CK-77.2) — before the person is
    # looked up or written. `row.consumed_at = now` on a row already read let
    # ONE LINK OPENED TWICE AT ONCE be redeemed twice: both openings read it
    # unconsumed, both assigned, both minted a session — a double click on
    # the email's link, whose text says it can be used once. The guard makes
    # the second opening's UPDATE wait on the first's row lock and then
    # re-evaluate: the stamp is set, the rowcount is 0, and the answer is the
    # uniform error, as for any used link. A link signs in once — and since
    # CK-115 so does its code, which is the same record: used at once, the
    # two give one session. (A return below without a commit — the pre-CK-6 refusal, and since CK-100 a new
    # address whose invitation has gone — rolls this stamp back with the
    # session, leaving the row exactly as it was.)
    consumed = await db.execute(
        update(MagicLinkToken)
        .where(
            MagicLinkToken.id == record_id,
            MagicLinkToken.consumed_at.is_(None),
            MagicLinkToken.expires_at > now,
        )
        .values(consumed_at=now)
    )
    if consumed.rowcount != 1:
        return None

    # The person and their newest accepted version, in one statement (CK-112).
    found = (
        await db.execute(select(Person, newest_acceptance()).where(Person.email == email))
    ).one_or_none()
    person, newest = found if found is not None else (None, None)
    if person is None and tos_version is None:
        # Pre-CK-6 token: no consent was collected when it was minted, so no
        # account may be created from it. (Existing people are unaffected.)
        return None

    if person is not None and tos_version is not None and (newest is None or tos_version > newest):
        # A RETURNING SIGN-IN UNDER NEWER TERMS (CK-112): the box was ticked
        # under a label naming a version newer than the account's newest
        # acceptance — today, an account that accepted 6 signing in from the
        # bundle that shows 7 — so that agreement is recorded, as sign-up
        # records it, and the person is not asked again after signing in. A
        # link that carried the same or an older version (a tab still on an
        # old bundle) records nothing: an older text never replaces a newer.
        db.add(
            TosAcceptance(
                person_id=person.id,
                version=tos_version,
                accepted_at=now,
                accepted_ip=client_ip(request),
            )
        )

    if person is None and not (
        is_reserved_address(email)
        or await db.scalar(select(_live_invitation(email, now)))
        or await _link_still_live(db, group_link_id, now)
    ):
        # SIGN-UP BY INVITATION, decided a second time (CK-100): the
        # invitation that admitted this address at request-link has been
        # revoked, has expired, or was accepted since — or, since CK-111, the
        # group link it arrived through has been turned off or has run out —
        # so no account is made. The uniform error, and nothing written.
        return None

    if person is None:
        # New account: local-part placeholder display name; the ToS acceptance
        # is recorded from the version the person actually agreed to on the
        # sign-in form (carried on the token row), never assumed. Every person
        # points at an accounts row (CK-12) — the anchor quota, subscription,
        # and keeping will reference.
        account = Account(kind=AccountKind.PERSON)
        db.add(account)
        await db.flush()
        account_id = account.id
        # TWO LINKS FOR ONE NEW ADDRESS AT ONCE (CK-77.2): each verify found
        # no person and inserted one, and the second violated `people.email`
        # at its flush — a 500. The person is written as an INSERT … ON
        # CONFLICT (email) DO NOTHING RETURNING: nothing returned means the
        # other link's verify created them first, so this request deletes the
        # account row it just inserted (an account with no person is the
        # orphan the verifier refuses — accounts == people + organizations),
        # re-reads the person by the address, and signs in as them. No ToS
        # row from this request: the one that created the person recorded it.
        # Nothing here is caught and nothing rolls back.
        person = (
            await db.execute(
                pg_insert(Person)
                .values(display_name=email.split("@", 1)[0], email=email, account_id=account_id)
                .on_conflict_do_nothing(index_elements=["email"])
                .returning(Person)
            )
        ).scalar_one_or_none()
        if person is not None:
            db.add(
                TosAcceptance(
                    person_id=person.id,
                    version=tos_version,
                    accepted_at=now,
                    accepted_ip=client_ip(request),
                )
            )
            # The first account's invitation is SPENT the moment its account
            # is made (CK-111): every live one for the address, in this
            # transaction, whichever way the address was admitted.
            await db.execute(
                update(AccountInvitation)
                .where(
                    AccountInvitation.destination == email,
                    AccountInvitation.consumed_at.is_(None),
                    AccountInvitation.expires_at > now,
                )
                .values(consumed_at=now)
            )
        else:
            await db.execute(delete(Account).where(Account.id == account_id))
            person = (
                await db.execute(select(Person).where(Person.email == email))
            ).scalar_one_or_none()
            if person is None:
                # The person who won is gone again already (deleted between
                # the two statements above — vanishingly rare): nothing to
                # sign in as. The uniform error; the session's close rolls the
                # consume and the account back, so the link is untouched.
                return None

    if group_link_id is not None:
        # The group's link they came through (CK-119.2), while it still works:
        # Groups shows them the group, and asking to join stays their press.
        link = await db.get(GroupLink, group_link_id)
        if link is not None and link_status(link, now) == VALID:
            await remember_opening(db, link, person.id)

    jwt = await mint_session(db, person, request, now)
    await db.commit()
    return jwt


@router.get("/verify")
async def verify(
    request: Request, db: AsyncSession = Depends(get_db), token: Text = ""
) -> RedirectResponse:
    now = datetime.now(timezone.utc)
    supplied_hash = hash_token(token)
    row = (
        await db.execute(select(MagicLinkToken).where(MagicLinkToken.token_hash == supplied_hash))
    ).scalar_one_or_none()
    if (
        row is None
        or not secrets.compare_digest(supplied_hash, row.token_hash)
        or row.consumed_at is not None
        or row.expires_at <= now
    ):
        return _callback_redirect(_ERROR_FRAGMENT)

    jwt = await _redeem(
        db,
        request,
        now,
        record_id=row.id,
        email=row.email,
        tos_version=row.tos_version,
        group_link_id=row.group_link_id,
    )
    return _callback_redirect(f"token={jwt}" if jwt is not None else _ERROR_FRAGMENT)


# The three refusals of a code (CK-115). None says whether the address has an
# account: a record that was never made, has run out, was replaced or used,
# and one whose address may no longer join all read `code_expired`.
CODE_REFUSALS = {
    "wrong_code": "That code isn't the one we sent.",
    "code_locked": "That code has been tried too many times.",
    "code_expired": "That code has expired or was already used.",
}


def _code_refused(code: str) -> HTTPException:
    return HTTPException(409, detail={"code": code, "message": CODE_REFUSALS[code]})


class VerifyCodeBody(BaseModel):
    # The 202's `request_id`, held by the browser that asked.
    request_id: UUID
    code: Text

    @field_validator("code")
    @classmethod
    def _six_digits(cls, value: str) -> str:
        """Spaces and hyphens dropped, as a person may type or paste them;
        what is left is six ASCII digits, or a 422 that counts as no try."""
        code = re.sub(r"[\s-]", "", value)
        if not re.fullmatch(r"[0-9]{6}", code):
            raise ValueError("The code is 6 digits.")
        return code


@router.post("/verify-code")
async def verify_code(
    body: VerifyCodeBody, request: Request, db: AsyncSession = Depends(get_db)
) -> dict:
    """Sign in with the 6-digit code from the email (CK-115; the ergonomics
    record §1). UNAUTHENTICATED, as the link is: the code, tried against the
    request the same browser made, is the authorization. In the body and never
    in an address, so it reaches no access line; this router has no logger."""
    now = datetime.now(timezone.utc)
    # THE TRY IS TAKEN FIRST, AND COMMITTED, BEFORE ANYTHING IS COMPARED. The
    # guarded UPDATE makes requests at once take turns on the row, each
    # re-reading the count, so no number of them gets a sixth try; and because
    # it is committed on its own, nothing that is refused below — a wrong code,
    # the day's limit, an address that may no longer join — gives one back.
    taken = (
        await db.execute(
            update(MagicLinkToken)
            .where(
                MagicLinkToken.id == body.request_id,
                MagicLinkToken.consumed_at.is_(None),
                MagicLinkToken.expires_at > now,
                MagicLinkToken.code_hash.is_not(None),
                MagicLinkToken.code_attempts < MAX_CODE_ATTEMPTS,
            )
            .values(code_attempts=MagicLinkToken.code_attempts + 1)
            .returning(
                MagicLinkToken.email,
                MagicLinkToken.code_hash,
                MagicLinkToken.tos_version,
                MagicLinkToken.group_link_id,
            )
            .execution_options(synchronize_session=False)
        )
    ).one_or_none()
    await db.commit()
    if taken is None:
        # No try left, or nothing to try: a record still waiting with its five
        # used is locked; anything else — unknown, run out, replaced, used, or
        # made before codes — reads as expired.
        locked = await db.scalar(
            select(
                exists().where(
                    MagicLinkToken.id == body.request_id,
                    MagicLinkToken.consumed_at.is_(None),
                    MagicLinkToken.expires_at > now,
                    MagicLinkToken.code_attempts >= MAX_CODE_ATTEMPTS,
                )
            )
        )
        raise _code_refused("code_locked" if locked else "code_expired")

    supplied = sign_in_code_hash(body.request_id, body.code, settings.session_secret)
    right = hmac.compare_digest(supplied, taken.code_hash)
    # THE DAY'S LIMIT (services/code_limit.py): checked and recorded in one
    # step, after the try above has bounded how many requests can be here.
    if not code_limit.store.take(taken.email, right=right):
        raise _code_refused("code_locked")
    if not right:
        raise _code_refused("wrong_code")

    jwt = await _redeem(
        db,
        request,
        now,
        record_id=body.request_id,
        email=taken.email,
        tos_version=taken.tos_version,
        group_link_id=taken.group_link_id,
    )
    if jwt is None:
        raise _code_refused("code_expired")
    # The passkey route's shape: no redirect to carry it, so it is the body.
    return {"token": jwt}


def _email_change_redirect(status: str) -> RedirectResponse:
    # Same fragment discipline as the sign-in callback (CK-6): the payload
    # rides the URL fragment, never the query string. Unlike the sign-in
    # verify's deliberately uniform error, the failure states here are
    # DISTINGUISHED — the person opened this link from their own inbox, so
    # telling them which thing went wrong costs nothing and a blank page is
    # never acceptable (kickoff CK-9).
    return RedirectResponse(
        f"{settings.app_base_url}/email-change#status={status}", status_code=302
    )


@router.get("/email-change/verify")
async def verify_email_change(db: AsyncSession = Depends(get_db), token: Text = "") -> RedirectResponse:
    """Complete an email change. UNAUTHENTICATED, deliberately: the person
    often opens the link on a different device with no session — the token IS
    the authorization, which is exactly why it is single-use, one hour,
    ≥32 bytes, hashed at rest, and compared with compare_digest."""
    now = datetime.now(timezone.utc)
    supplied_hash = hash_token(token)
    row = (
        await db.execute(
            select(EmailChangeRequest).where(EmailChangeRequest.token_hash == supplied_hash)
        )
    ).scalar_one_or_none()
    if row is None or not secrets.compare_digest(supplied_hash, row.token_hash):
        return _email_change_redirect("invalid")
    if row.consumed_at is not None:
        return _email_change_redirect("used")
    if row.expires_at <= now:
        return _email_change_redirect("expired")
    # Plain values, captured BEFORE any write (CK-77.1): the backstop below
    # rolls back, which expires every object this session holds.
    request_id, new_email, person_id = row.id, row.new_email, row.person_id
    requested_session_id = row.requested_session_id

    # THE CONSUME (CK-107; CK-77.2's shape): one guarded UPDATE whose
    # rowcount decides, so the same link opened twice at once moves the
    # address once — the second waits on this row's lock, finds it spent and
    # answers `used`. Every refusal below returns after a rollback, so the
    # token is spent only with the change it proves.
    consumed = await db.execute(
        update(EmailChangeRequest)
        .where(
            EmailChangeRequest.id == request_id,
            EmailChangeRequest.consumed_at.is_(None),
            EmailChangeRequest.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount == 0:
        fresh = (
            await db.execute(
                select(EmailChangeRequest.consumed_at).where(EmailChangeRequest.id == request_id)
            )
        ).first()
        if fresh is None:
            return _email_change_redirect("invalid")
        return _email_change_redirect("used" if fresh.consumed_at is not None else "expired")

    # The race is real: two people can request the same new address inside the
    # window, and only the request endpoint's availability check has run so
    # far. Re-check inside this transaction; people.email's UNIQUE constraint
    # backstops it — caught below since CK-107, where until then its
    # violation escaped as a 500 whose traceback printed the address. The
    # token is deliberately NOT consumed on this failure — the proof of inbox
    # control stands, so if the address frees up within the hour (the holder
    # deletes their account), retrying the link is correct.
    holder = (
        await db.execute(select(Person.id).where(Person.email == new_email))
    ).first()
    if holder is not None:
        await db.rollback()
        return _email_change_redirect("taken")

    person = await db.get(Person, person_id)
    if person is None or person.anonymized_at is not None:
        # Deletion purges this table in the same transaction that anonymizes,
        # so this arm should be unreachable — belt and braces, same as the
        # auth gate's anonymized check.
        await db.rollback()
        return _email_change_redirect("invalid")

    # One transaction: the address moves, the token dies, outstanding requests
    # die, and every other session dies — email is the credential, so a change
    # must not leave old sessions alive. The requesting session survives (the
    # device the person asked from stays signed in); if it was revoked in the
    # meantime it stays revoked — being spared here never resurrects anything.
    try:
        # THE TRY ENCLOSES EVERYTHING FROM THE FIRST CONFLICTING WRITE TO THE
        # COMMIT (CK-77.1): the address is flushed by the next statement —
        # autoflush — so a UNIQUE violation surfaces at the first UPDATE
        # below, not at the commit.
        person.email = new_email
        person.updated_at = now
        await db.execute(
            update(EmailChangeRequest)
            .where(
                EmailChangeRequest.person_id == person_id,
                EmailChangeRequest.id != request_id,
                EmailChangeRequest.consumed_at.is_(None),
                EmailChangeRequest.expires_at > now,
            )
            .values(expires_at=now)
        )
        await db.execute(
            update(Session)
            .where(
                Session.person_id == person_id,
                Session.id != requested_session_id,
                Session.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await end_devices(db, AlertDevice.person_id == person_id, AlertDevice.session_id != requested_session_id)
        # A waiting deletion link dies too (CK-109): it proved an address
        # the account no longer has, so a new one goes to the new address.
        await db.execute(
            update(AccountDeletionRequest)
            .where(
                AccountDeletionRequest.person_id == person_id,
                AccountDeletionRequest.consumed_at.is_(None),
                AccountDeletionRequest.expires_at > now,
            )
            .values(expires_at=now)
        )
        await db.commit()
    except IntegrityError:
        # The address was taken meanwhile, after the check above: nothing
        # moved, the token unspent, and nothing of the driver's words — which
        # name the address — reaches a log.
        await db.rollback()
        return _email_change_redirect("taken")
    return _email_change_redirect("success")


class DeletionTokenBody(BaseModel):
    """The deletion link's token, in a POST body and nowhere else (CK-109):
    never an address, so no request line, access log or proxy holds it."""

    model_config = ConfigDict(extra="forbid")

    token: Text


async def _deletion_request(
    db: AsyncSession, token: str
) -> tuple[Optional[AccountDeletionRequest], Optional[Person]]:
    """The link's row and its person, in ONE statement — the read
    `test_concurrent_consumes.py` stages the second confirm after."""
    supplied_hash = hash_token(token)
    found = (
        await db.execute(
            select(AccountDeletionRequest, Person)
            .join(Person, Person.id == AccountDeletionRequest.person_id)
            .where(AccountDeletionRequest.token_hash == supplied_hash)
        )
    ).first()
    if found is None or not secrets.compare_digest(supplied_hash, found[0].token_hash):
        return None, None
    return found[0], found[1]


def _deletion_status(
    row: Optional[AccountDeletionRequest], person: Optional[Person], now: datetime
) -> str:
    # `used` means consumed, which only a deletion does, so the page can say
    # the account is already deleted. A waiting link for a person deleted
    # some other way is a state no route leaves (the deletion deletes every
    # waiting link): read as invalid, never as ready.
    if row is None or person is None:
        return "invalid"
    if row.consumed_at is not None:
        return "used"
    if person.anonymized_at is not None:
        return "invalid"
    if row.expires_at <= now:
        return "expired"
    return "ready"


@router.post("/account-deletion/preview")
async def preview_account_deletion(
    body: DeletionTokenBody, db: AsyncSession = Depends(get_db)
) -> dict:
    """What the link's page shows on opening (CK-109). UNAUTHENTICATED: the
    token is the authorization. Reads and changes nothing — a page's
    opening, a scanner or a preview never deletes. The address is named only
    when the link is live, to whoever holds it, who holds that inbox."""
    row, person = await _deletion_request(db, body.token)
    status = _deletion_status(row, person, datetime.now(timezone.utc))
    if status == "ready":
        return {"status": "ready", "email": person.email}
    return {"status": status}


def _deletion_refused(code: str) -> HTTPException:
    return HTTPException(409, detail={"code": code, "message": f"this deletion link is {code}"})


@router.post("/account-deletion/confirm", status_code=204)
async def confirm_account_deletion(
    body: DeletionTokenBody, db: AsyncSession = Depends(get_db)
) -> None:
    """Delete the account, on the press on the link's page and never on a
    GET (CK-109; the content-removal record §5.1 item 2). UNAUTHENTICATED:
    the token is the authorization — the person proved the inbox by opening
    the link and confirmed by pressing.

    A dead link is a 409 with its code — `invalid`, `used` or `expired` —
    and changes nothing. Then the contract (services/account_deletion.py):
    Stripe FIRST, before any write, a refusal a 503 with the link unspent,
    so it works again within its hour; then ONE transaction — the guarded
    consume, every leg of the deletion, the person's other links deleted —
    one commit. The consumed row stays until the reaper takes it."""
    now = datetime.now(timezone.utc)
    row, person = await _deletion_request(db, body.token)
    status = _deletion_status(row, person, now)
    if status != "ready":
        raise _deletion_refused(status)
    request_id = row.id

    try:
        await account_deletion.close_billing(db, person)
    except billing.ProviderError:
        raise HTTPException(
            503,
            detail={
                "code": BILLING_UNAVAILABLE,
                "message": "your plan couldn't be closed just now, so nothing was deleted; try again in a moment",
            },
        )

    # THE CONSUME (CK-107's shape): one guarded UPDATE whose rowcount
    # decides, so a link pressed twice at once deletes once — the second
    # waits on this row's lock, finds it spent and answers `used` with
    # nothing written. Nothing has been written before it.
    consumed = await db.execute(
        update(AccountDeletionRequest)
        .where(
            AccountDeletionRequest.id == request_id,
            AccountDeletionRequest.consumed_at.is_(None),
            AccountDeletionRequest.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount == 0:
        fresh = (
            await db.execute(
                select(AccountDeletionRequest.consumed_at).where(
                    AccountDeletionRequest.id == request_id
                )
            )
        ).first()
        if fresh is None:
            raise _deletion_refused("invalid")
        raise _deletion_refused("used" if fresh.consumed_at is not None else "expired")

    await account_deletion.delete_account(db, person, now, keep_request_id=request_id)
    # One commit = one transaction: the consume, the anonymization,
    # auth-material deletion, the kept-status lapse, the group roles' lapse,
    # the chats' places and reactions, the billing rows' and the other
    # links' deletion land together or not at all.
    await db.commit()


@router.get("/me")
async def me(ctx: AuthContext = Depends(get_auth_context_before_terms)) -> dict:
    return {
        "id": str(ctx.person.id),
        "display_name": ctx.person.display_name,
        "email": ctx.person.email,
        # The auth context is what the frontend holds; timezone rides along so
        # the client can tell "never captured" (null) from a set value (CK-7).
        "timezone": ctx.person.timezone,
        # The caller's OWN account id (CK-20) — keeping and hosting are account
        # facts (gatherings.host_account_id), so the client needs this to
        # compare against them; it discloses nothing about anyone else.
        "account_id": str(ctx.person.account_id),
        # Whether this deploy offers plans (CK-111): true exactly when
        # BILLING_MODE is stripe. About the deploy, not the person; the
        # frontend hides every plan screen without it (lib/billing.ts).
        "plans_offered": settings.plans_offered,
        # Whether this deploy sends alerts (CK-119): about the deploy too, and
        # the app shows nothing of them without it.
        "alerts_offered": settings.alerts_offered,
        # Whether the person has accepted the current terms (CK-112): false,
        # and every route behind a session but seven refuses them 403
        # terms_not_accepted until POST /me/terms-acceptance.
        "terms_current": ctx.terms_current,
    }


@router.post("/logout", status_code=204)
async def logout(
    ctx: AuthContext = Depends(get_auth_context_before_terms), db: AsyncSession = Depends(get_db)
) -> None:
    ctx.session.revoked_at = datetime.now(timezone.utc)
    # Alerts belong to the sign-in (CK-119): none is sent here after it.
    await end_devices(db, AlertDevice.session_id == ctx.session.id)
    await db.commit()

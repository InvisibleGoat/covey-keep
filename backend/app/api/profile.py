import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictInt, field_validator, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import RATE_WINDOW
from app.api.deps import (
    TOS_VERSION,
    AuthContext,
    client_ip,
    get_auth_context,
    get_auth_context_before_terms,
    get_db,
    newest_acceptance,
    normalize_email,
)
from app.brand import PRODUCT_NAME
from app.config import settings
from app.models import AccountDeletionRequest, EmailChangeRequest, Person, TosAcceptance
from app.security import hash_token
from app.services.account_deletion import ANONYMIZED_DISPLAY_NAME
from app.services.email import send_email
from app.services.retention import purge_stale
from app.text import Text

router = APIRouter(prefix="/me", tags=["me"])

MAX_DISPLAY_NAME_LENGTH = 120

# One hour, not the magic link's 15 minutes: the person has to reach a
# DIFFERENT inbox, possibly on another device, and a link that dies mid-task
# trains people to distrust it.
EMAIL_CHANGE_TOKEN_TTL = timedelta(hours=1)
# Same window and ceiling as /auth/request-link, keyed per person.
MAX_EMAIL_CHANGE_REQUESTS_PER_PERSON = 5

# The one and only /me/email-change success body. Byte-identical whether or
# not the target address already belongs to another account — a signed-in
# prober is still a prober, and this is the same enumeration oracle CK-5
# closed on /auth/request-link. It must never gain a send-status field.
# Pinned by test.
EMAIL_CHANGE_RESPONSE = {
    "detail": "If that address can receive email, a confirmation link is on its way."
}

# A deletion link (CK-109): an hour, like the email change's, because the
# person may open it on another device; the same window and ceiling as
# /auth/request-link, keyed per person — constants of their own, the same
# values.
ACCOUNT_DELETION_TOKEN_TTL = timedelta(hours=1)
ACCOUNT_DELETION_RATE_WINDOW = RATE_WINDOW
MAX_ACCOUNT_DELETION_REQUESTS_PER_PERSON = 5

# The one /me/account-deletion success body: it names no token and no
# address.
ACCOUNT_DELETION_RESPONSE = {"detail": "A link to delete your account is on its way."}


@lru_cache(maxsize=1)
def iana_zones() -> frozenset[str]:
    # available_timezones() walks the tzdata files, so compute once per
    # process. The set includes links/aliases (Asia/Calcutta, US/Eastern),
    # which browsers still report — accept them; render-time normalization is
    # not this endpoint's job.
    return frozenset(available_timezones())


class ProfilePatch(BaseModel):
    # Nothing else on people is patchable. Email is deliberately NOT here —
    # changing the sign-in address is a security surface of its own (CK-9),
    # never a settings-form field. extra="forbid" makes an attempt a 422
    # instead of a silent no-op.
    model_config = ConfigDict(extra="forbid")

    display_name: Optional[Text] = None
    timezone: Optional[Text] = None

    @field_validator("display_name")
    @classmethod
    def _non_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("display name cannot be empty")
        if len(value) > MAX_DISPLAY_NAME_LENGTH:
            raise ValueError(f"display name is limited to {MAX_DISPLAY_NAME_LENGTH} characters")
        return value

    @field_validator("timezone")
    @classmethod
    def _recognized_iana_zone(cls, value: Optional[str]) -> Optional[str]:
        # An IANA zone NAME, never a UTC offset: offsets are wrong twice a year
        # and carry no DST rules. Validated against the tz database rather than
        # a hand-maintained list.
        if value is None:
            return None
        if value not in iana_zones():
            raise ValueError("not a recognized IANA time zone (e.g. America/Chicago)")
        return value

    @model_validator(mode="after")
    def _something_to_patch(self) -> "ProfilePatch":
        if self.display_name is None and self.timezone is None:
            raise ValueError("nothing to update — provide display_name and/or timezone")
        return self


def _profile_body(person: Person) -> dict:
    return {
        "id": str(person.id),
        "display_name": person.display_name,
        "email": person.email,
        "timezone": person.timezone,
        "updated_at": person.updated_at.isoformat() if person.updated_at else None,
    }


@router.get("/profile")
async def get_profile(ctx: AuthContext = Depends(get_auth_context)) -> dict:
    return _profile_body(ctx.person)


@router.patch("/profile")
async def patch_profile(
    body: ProfilePatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    person = ctx.person
    if body.display_name is not None:
        person.display_name = body.display_name
    if body.timezone is not None:
        person.timezone = body.timezone
    person.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return _profile_body(person)


class EmailChangeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_email: Text

    @field_validator("new_email")
    @classmethod
    def _normalize(cls, value: str) -> str:
        return normalize_email(value)


@router.post("/email-change", status_code=202)
async def request_email_change(
    body: EmailChangeBody,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Start an email change (CK-9). Email is the credential, not a profile
    field — nothing moves until the person proves control of the new inbox by
    opening the link sent there. The current address gets a plain notice (no
    link, no token, no new address) so a hijacked session is VISIBLE to the
    real owner rather than silent.
    """
    person = ctx.person
    now = datetime.now(timezone.utc)

    # Reap email-change rows more than PURGE_GRACE past expiry (CK-24). A row
    # carries an unverified new_email — sometimes an address belonging to a
    # third party, written deliberately when the address is taken (below) —
    # and has no reason to outlive its link. Keyed off expires_at, NEVER
    # consumed_at, with PURGE_GRACE > RATE_WINDOW: the per-person count below
    # must tally superseded rows too — see services/retention.py.
    await purge_stale(db, EmailChangeRequest, EmailChangeRequest.expires_at, now)

    # Rate limit per person, same window and ceiling as /auth/request-link.
    # Counted over ALL request rows — a row is inserted below whether or not
    # the target address is free, precisely so this count cannot diverge
    # between the two cases (a 429 that only free addresses can trip would be
    # the enumeration oracle wearing a rate limit).
    request_count = await db.scalar(
        select(func.count())
        .select_from(EmailChangeRequest)
        .where(
            EmailChangeRequest.person_id == person.id,
            EmailChangeRequest.created_at > now - RATE_WINDOW,
        )
    )
    if request_count >= MAX_EMAIL_CHANGE_REQUESTS_PER_PERSON:
        raise HTTPException(429, "Too many email change requests. Try again later.")

    # A new request supersedes any outstanding one, in both branches alike.
    await db.execute(
        update(EmailChangeRequest)
        .where(
            EmailChangeRequest.person_id == person.id,
            EmailChangeRequest.consumed_at.is_(None),
            EmailChangeRequest.expires_at > now,
        )
        .values(expires_at=now)
    )

    # Taken = held by ANY account, the requester's own included (changing to
    # your current address is a no-op wearing a request). The caller must not
    # be able to tell: same response, same DB writes, and the only branch
    # difference below is whether the verification link goes out.
    taken = (
        await db.execute(select(Person.id).where(Person.email == body.new_email))
    ).first() is not None

    raw_token = secrets.token_urlsafe(32)
    db.add(
        EmailChangeRequest(
            person_id=person.id,
            requested_session_id=ctx.session.id,
            new_email=body.new_email,
            token_hash=hash_token(raw_token),
            expires_at=now + EMAIL_CHANGE_TOKEN_TTL,
            requested_ip=client_ip(request),
        )
    )
    # Commit before any send, mirroring /auth/request-link: the request row
    # exists whether or not delivery works. When the address is taken the raw
    # token simply goes out of scope here — never sent, never stored, and the
    # row it hashes into is an unusable rate-limit tally.
    await db.commit()

    if not taken:
        # The link goes to the NEW address: controlling that inbox is the
        # entire proof.
        await send_email(
            to=body.new_email,
            subject=f"Confirm your new {PRODUCT_NAME} sign-in email",
            body=(
                "A request was made to make this address the sign-in email for a "
                f"{PRODUCT_NAME} account.\n\n"
                f"Confirm the change: {settings.api_base_url}/auth/email-change/verify?token={raw_token}\n\n"
                "This link expires in 1 hour and can be used once. If you didn't "
                "expect this, you can ignore this email and nothing will change."
            ),
        )

    # The old address is notified in both branches: a change WAS requested, and
    # this notice is what makes a session hijack visible to the real owner.
    # Deliberately no action link, no token, and no mention of the new address
    # — this goes to a party who may no longer control the account. A send
    # failure degrades (send_email never raises) and must not fail the request.
    if person.email is not None:
        await send_email(
            to=person.email,
            subject=f"A change to your {PRODUCT_NAME} sign-in email was requested",
            body=(
                f"Someone signed in to your {PRODUCT_NAME} account asked to change its "
                "sign-in email address just now.\n\n"
                "If this was you, check the new address's inbox for the "
                "confirmation link.\n\n"
                "If this wasn't you, someone with access to your account made the "
                "request. You can cancel it from Settings, and your sign-in email "
                "will not change unless the confirmation link is used."
            ),
        )
    return EMAIL_CHANGE_RESPONSE


@router.delete("/email-change", status_code=204)
async def cancel_email_change(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Cancel any outstanding email-change request (the settings screen's
    pending-state cancel, and the remedy the old-address notice points at).
    Idempotent: nothing outstanding is still a 204."""
    now = datetime.now(timezone.utc)
    await db.execute(
        update(EmailChangeRequest)
        .where(
            EmailChangeRequest.person_id == ctx.person.id,
            EmailChangeRequest.consumed_at.is_(None),
            EmailChangeRequest.expires_at > now,
        )
        .values(expires_at=now)
    )
    await db.commit()


class AccountDeletionAsk(BaseModel):
    """The ask carries nothing (CK-109): no typed word, no address — the
    link goes to the account's own address, and the proof is that inbox.
    `{}` or no body at all; any field a 422."""

    model_config = ConfigDict(extra="forbid")


class TermsAcceptanceBody(BaseModel):
    """`{"version": 7}` (CK-112): the version the person accepted on the
    terms screen — a strict integer, exactly TOS_VERSION. An older number is
    not an agreement to the current terms and a newer one names no text, so
    anything else is a 422 at `version`, and nothing is written."""

    model_config = ConfigDict(extra="forbid")

    version: StrictInt

    @field_validator("version")
    @classmethod
    def _current(cls, value: int) -> int:
        if value != TOS_VERSION:
            raise ValueError("not the current terms version")
        return value


@router.post("/terms-acceptance", status_code=204)
async def accept_terms(
    body: TermsAcceptanceBody,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context_before_terms),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Accept the current terms (CK-112) — the terms screen's Accept and
    continue, after sign-in, for an account whose newest acceptance is older.
    Writes one `tos_acceptances` row — the version, the time and the network
    address, as sign-up does — when the newest is older, and nothing when it
    is already current; 204 either way, so a second press is harmless. The
    person's row is locked first and the newest read again under it, so two
    presses at once take turns and write one row (the CK-77.2 rule)."""
    person_id = ctx.person.id
    newest = (
        await db.execute(
            select(newest_acceptance()).where(Person.id == person_id).with_for_update(of=Person)
        )
    ).scalar_one()
    if newest != TOS_VERSION:
        db.add(
            TosAcceptance(
                person_id=person_id,
                version=body.version,
                accepted_at=datetime.now(timezone.utc),
                accepted_ip=client_ip(request),
            )
        )
    await db.commit()


@router.post("/account-deletion", status_code=202)
async def request_account_deletion(
    body: Optional[AccountDeletionAsk] = None,
    # Served before the current terms are accepted (CK-112): the terms
    # screen's Delete your account asks for the link here.
    ctx: AuthContext = Depends(get_auth_context_before_terms),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ask to delete the account (CK-109; the content-removal record §5.1
    item 2): a live session asks, and a link goes to the account's OWN
    address. Nothing is deleted here — a borrowed laptop can ask, and only
    the inbox can delete. The link opens a frontend page,
    `${APP_BASE_URL}/account-deletion#token=<raw>`, its token in the URL
    FRAGMENT, which rides no request, so a mail scanner fetching the link
    sends no token anywhere; the page deletes only on the person's press
    (`POST /auth/account-deletion/confirm`, api/auth.py)."""
    person = ctx.person
    now = datetime.now(timezone.utc)

    # Reap deletion links more than PURGE_GRACE past expiry, the email
    # change's way: keyed off expires_at, NEVER consumed_at, with
    # PURGE_GRACE > RATE_WINDOW, so the count below tallies superseded rows.
    await purge_stale(db, AccountDeletionRequest, AccountDeletionRequest.expires_at, now)

    # Rate limit per person, every row counted.
    request_count = await db.scalar(
        select(func.count())
        .select_from(AccountDeletionRequest)
        .where(
            AccountDeletionRequest.person_id == person.id,
            AccountDeletionRequest.created_at > now - ACCOUNT_DELETION_RATE_WINDOW,
        )
    )
    if request_count >= MAX_ACCOUNT_DELETION_REQUESTS_PER_PERSON:
        raise HTTPException(429, "Too many deletion links asked for. Try again later.")

    # A new link supersedes any outstanding one: only the newest works.
    await db.execute(
        update(AccountDeletionRequest)
        .where(
            AccountDeletionRequest.person_id == person.id,
            AccountDeletionRequest.consumed_at.is_(None),
            AccountDeletionRequest.expires_at > now,
        )
        .values(expires_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    db.add(
        AccountDeletionRequest(
            person_id=person.id,
            token_hash=hash_token(raw_token),
            expires_at=now + ACCOUNT_DELETION_TOKEN_TTL,
        )
    )
    # Commit before the send, as every link does: the row exists whether or
    # not delivery works.
    await db.commit()

    if person.email is not None:
        link = f"{settings.app_base_url}/account-deletion#token={raw_token}"
        await send_email(
            to=person.email,
            subject=f"Delete your {PRODUCT_NAME} account?",
            body=(
                f"Someone signed in to your {PRODUCT_NAME} account asked to delete it.\n\n"
                "If that was you, open this link. Your account is deleted only when you "
                "confirm on the page it opens:\n"
                f"{link}\n\n"
                "Deleting your account removes your email address and your name. Your photos, "
                "messages and answers stay in their groups and gatherings, under "
                f'"{ANONYMIZED_DISPLAY_NAME}". This cannot be undone.\n\n'
                "The link works for 1 hour and can be used once. If you didn't ask for this, "
                "ignore this email and nothing will be deleted."
            ),
        )
    return ACCOUNT_DELETION_RESPONSE

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import AsyncIterator, Optional
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import async_session_factory
from app.models import Person, Session, TosAcceptance
from app.security import decode_session_jwt

# Trusted-device session lifetime (CK-9, decisions/2026-08-20-sign-in-ergonomics.md
# §2). The window SLIDES: an authenticated request pushes expires_at forward, so
# a device that visits a few times a year stays signed in — but never past the
# absolute cap, which forces one re-authentication a year and is what "trusted
# device" actually means. Accepted and recorded: a longer session is a longer
# window for a lost device; tolerable while sessions stay individually revocable
# and the asset is family photographs — NOT a posture for org tiers holding
# payment instruments.
SESSION_TTL = timedelta(days=90)
SESSION_ABSOLUTE_CAP = timedelta(days=365)
# Refresh only when last_seen_at has gone stale — otherwise every authenticated
# call becomes a database write for no benefit.
SESSION_REFRESH_THRESHOLD = timedelta(hours=24)

# The terms the sign-in form presents today, and that every account must have
# accepted to use anything behind a session (CK-112). 1 = the CK-26 private
# test notice; 2 = the notice as revised at CK-73.3; 3 = version 2 with
# CK-83b's paragraph on covers; 4 = version 3 with CK-100's photos and email
# paragraphs; 5 = version 4 with CK-102's paragraph on the chat; 6 = version 5
# with CK-104's sentences on reactions, how far a person has read and typing;
# 7 = the published Terms of Service and Privacy Policy (CK-112); 8 = version
# 7 with the photo backup and the database's backups (CK-114); 9 = version 8
# with the 6-digit sign-in code (CK-115); 10 = version 9 with a group's past
# messages, which its admin can open to every member (CK-116). The sign-in
# validator keeps accepting every version from 1 up to this one: a browser
# still on an old bundle showed its user that version's text, and the number
# it sends is then the TRUE record of what they agreed to. Never renumber an
# existing version, and never narrow the lower bound
# (decisions/2026-08-31-private-alpha-scope.md §3, §3.1). It lives here, not
# in api/auth.py, because the gate below reads it and auth.py imports this
# module; auth.py imports it from here.
TOS_VERSION = 10

# The refusal of a person whose newest acceptance is older than TOS_VERSION:
# a 403 in the code-bearing shape (`{"detail": {"code", "message"}}`), the
# shape the deletion link's and the billing refusals use, so the frontend
# switches on the code and never the words.
TERMS_NOT_ACCEPTED = "terms_not_accepted"


async def get_db() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as db:
        yield db


def client_ip(request: Request) -> Optional[str]:
    # request.client is the real client (not Render's load balancer) only
    # because the deployed start command (render.yaml) runs uvicorn with
    # --proxy-headers --forwarded-allow-ips="*", which rewrites the peer
    # address from X-Forwarded-For at the server layer. Never hand-parse
    # forwarding headers here — that would be a second, divergent
    # implementation of what uvicorn already does.
    return request.client.host if request.client else None


def normalize_email(value: str) -> str:
    """Trim + lowercase, syntactic validation only. Raises ValueError on
    garbage shape — shared by every endpoint that accepts an address, so the
    same string always normalizes the same way."""
    value = value.strip().lower()
    if "@" not in value.strip("@") or " " in value or len(value) > 320:
        raise ValueError("not an email address")
    return value


@dataclass
class AuthContext:
    person: Person
    session: Session
    # Whether the person's newest acceptance is TOS_VERSION. True on every
    # context get_auth_context returns; read by the seven routes the second
    # dependency serves (`/auth/me` says it).
    terms_current: bool = True


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Not authenticated.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def newest_acceptance():
    """The person's newest accepted version, as a scalar subquery correlated
    to `Person` — read in the statement that loads the person, so the gate
    adds no statement to any request (CK-112)."""
    return (
        select(func.max(TosAcceptance.version))
        .where(TosAcceptance.person_id == Person.id)
        .correlate(Person)
        .scalar_subquery()
    )


async def _authenticate(db: AsyncSession, authorization: Optional[str]) -> AuthContext:
    """Resolve the bearer JWT to a live person + session.

    A valid signature alone is NOT sufficient: the sessions row must exist and
    be neither expired nor revoked — that row is what makes the JWT revocable.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized()
    payload = decode_session_jwt(authorization.removeprefix("Bearer "), settings.session_secret)
    if payload is None:
        raise _unauthorized()
    try:
        session_id = UUID(str(payload.get("sid")))
        person_id = UUID(str(payload.get("sub")))
    except ValueError:
        raise _unauthorized()

    session = await db.get(Session, session_id)
    now = datetime.now(timezone.utc)
    if (
        session is None
        or session.person_id != person_id
        or session.revoked_at is not None
        or session.expires_at <= now
    ):
        raise _unauthorized()

    loaded = (
        await db.execute(select(Person, newest_acceptance()).where(Person.id == person_id))
    ).one_or_none()
    person, newest = loaded if loaded is not None else (None, None)
    if person is None or person.anonymized_at is not None:
        # An anonymized person is no longer a user. Deletion hard-deletes the
        # sessions rows, so normally this arm is unreachable — but a token
        # minted before deletion must fail HERE too, not merely usually: this
        # check is what makes the guarantee true rather than likely (CK-8).
        raise _unauthorized()

    # Sliding window (CK-9). This point is only reachable for a live session —
    # the 401s above are what guarantee a revoked or expired session is never
    # extended (resurrecting one would break the revocation guarantee deletion
    # and email change both depend on). Refresh at most ~daily, never past the
    # absolute cap, and never backwards.
    if session.last_seen_at is None or now - session.last_seen_at >= SESSION_REFRESH_THRESHOLD:
        session.last_seen_at = now
        slid = min(now + SESSION_TTL, session.issued_at + SESSION_ABSOLUTE_CAP)
        if slid > session.expires_at:
            session.expires_at = slid
        await db.commit()
    return AuthContext(person=person, session=session, terms_current=newest == TOS_VERSION)


async def get_auth_context(
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
) -> AuthContext:
    """Every route behind a session: a live person + session whose terms are
    current. A person whose newest acceptance is older is refused 403
    `terms_not_accepted` — after the 401s, and after the session slides, so a
    person reading the new terms keeps their session (CK-112)."""
    ctx = await _authenticate(db, authorization)
    if not ctx.terms_current:
        raise HTTPException(
            status_code=403,
            detail={"code": TERMS_NOT_ACCEPTED, "message": "accept the current terms to continue"},
        )
    return ctx


async def get_auth_context_before_terms(
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
) -> AuthContext:
    """Everything get_auth_context does but the terms check, on exactly the
    seven routes a person who has not accepted the current terms may still
    use: `GET /auth/me`, `POST /auth/logout`, `POST /me/terms-acceptance`,
    `POST /me/account-deletion`, `GET /gatherings`,
    `GET /gatherings/{gathering_id}/media` and
    `POST /gatherings/{gathering_id}/media/downloads` — reading who they are,
    signing out, accepting, and the two ways to leave with their photos or
    their account. tests/test_terms_acceptance.py enumerates every route, so a
    route added here is a decision, never an accident."""
    return await _authenticate(db, authorization)

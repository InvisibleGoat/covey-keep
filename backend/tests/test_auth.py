import re
from datetime import datetime, timedelta, timezone
from uuid import UUID
from pathlib import Path

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app import __version__
from app.api import auth as auth_api
from app.api.auth import MAX_REQUESTS_PER_EMAIL
from app.config import settings
from app.main import app
from app.models import MagicLinkToken, Person, Session, TosAcceptance
from app.services import email as email_service

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

LINK_RE = re.compile(r"http://testserver/auth/verify\?token=[A-Za-z0-9_\-]+")

# Verify answers with a 302 into the frontend callback; the payload rides the
# URL fragment (never the query string — fragments don't reach servers or logs).
TOKEN_REDIRECT_RE = re.compile(
    r"^http://localhost:5173/auth/callback"
    r"#token=[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+$"
)
ERROR_REDIRECT = "http://localhost:5173/auth/callback#error=invalid_link"


def without_request_id(response) -> bytes:
    """A 202's bytes with its `request_id` — a UUID, there for everyone and
    new every time (CK-115) — put aside, so two answers can be compared byte
    for byte on everything else."""
    request_id = response.json()["request_id"]
    assert str(UUID(request_id)) == request_id
    assert response.content.count(request_id.encode()) == 1
    return response.content.replace(request_id.encode(), b"<request id>")


async def _request_link(client, address: str):
    # The sign-in form always submits affirmative ToS consent (it cannot know
    # whether the address is new — that would be enumeration), at the version
    # the current bundle presents. Version 1 — what a browser still on the old
    # bundle sends — is pinned by its own test below, not by this helper.
    return await client.post(
        "/auth/request-link",
        json={"email": address, "tos_accepted": True, "tos_version": auth_api.TOS_VERSION},
    )


async def _capture_link(client, capsys, address: str) -> str:
    response = await _request_link(client, address)
    assert response.status_code == 202
    out = capsys.readouterr().out
    match = LINK_RE.search(out)
    assert match, f"no magic link in console output: {out!r}"
    return match.group(0)


async def _verify(client, link: str) -> str:
    """GET the magic link and return the redirect Location."""
    response = await client.get(link)
    assert response.status_code == 302, response.text
    return response.headers["location"]


async def _sign_in(client, capsys, address: str) -> str:
    link = await _capture_link(client, capsys, address)
    location = await _verify(client, link)
    match = TOKEN_REDIRECT_RE.match(location)
    assert match, f"expected a token-fragment redirect, got {location!r}"
    return location.split("#token=", 1)[1]


async def test_happy_path_end_to_end(client, capsys, db_session_factory):
    jwt = await _sign_in(client, capsys, "Maya.Finch@Example.com ")

    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {jwt}"})
    assert me.status_code == 200
    body = me.json()
    # Email normalized; display name defaults to the local part.
    assert body["email"] == "maya.finch@example.com"
    assert body["display_name"] == "maya.finch"

    async with db_session_factory() as db:
        people = (await db.execute(select(Person))).scalars().all()
        assert len(people) == 1
        tos = (await db.execute(select(TosAcceptance))).scalars().all()
        assert len(tos) == 1
        # The row records the version the sign-in form SENT — the current
        # bundle's TOS_VERSION (12 since CK-119.2, 11 since CK-119, 10 since CK-116, 9 since CK-115, 8 since CK-114, 7 since CK-112, 6 since CK-104, 5 since CK-102, 4 since CK-100, 3 since CK-83b, 2 since CK-73.3; this read 1 until then, when the
        # helper sent 1). Version 1 still recording 1 has its own test below.
        assert tos[0].version == auth_api.TOS_VERSION
        assert tos[0].person_id == people[0].id
        token_row = (await db.execute(select(MagicLinkToken))).scalars().one()
        assert token_row.consumed_at is not None
        session_row = (await db.execute(select(Session))).scalars().one()
        assert session_row.revoked_at is None
        # 90-day sliding trusted-device session (CK-9; was 30 fixed days
        # through CK-8 — the single assertion updated by the change). The
        # /auth/me call above already slid the window by a few milliseconds
        # (first authenticated request), so assert length, not exact equality.
        lifetime = session_row.expires_at - session_row.issued_at
        assert timedelta(days=90) <= lifetime < timedelta(days=90, minutes=5)

    # A returning sign-in reuses the person — no duplicate account, no second ToS row.
    await _sign_in(client, capsys, "maya.finch@example.com")
    async with db_session_factory() as db:
        assert (await db.scalar(select(func.count()).select_from(Person))) == 1
        assert (await db.scalar(select(func.count()).select_from(TosAcceptance))) == 1


async def test_me_carries_the_callers_account_id(client, capsys, db_session_factory):
    # CK-20: keeping and hosting are ACCOUNT facts (gatherings.host_account_id),
    # so the client needs its own account id to compare against them — the
    # comparison the gathering detail's edit gate makes. It is the caller's own
    # id and discloses nothing about anyone else.
    jwt = await _sign_in(client, capsys, "accountful@example.com")
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {jwt}"})
    assert me.status_code == 200
    async with db_session_factory() as db:
        person = (await db.execute(select(Person))).scalars().one()
    assert me.json()["account_id"] == str(person.account_id)


async def test_expired_token_rejected(client, capsys, db_session_factory):
    link = await _capture_link(client, capsys, "late@example.com")
    async with db_session_factory() as db:
        row = (await db.execute(select(MagicLinkToken))).scalars().one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()
    assert (await _verify(client, link)) == ERROR_REDIRECT


async def test_reused_token_rejected(client, capsys):
    link = await _capture_link(client, capsys, "replay@example.com")
    assert TOKEN_REDIRECT_RE.match(await _verify(client, link))
    assert (await _verify(client, link)) == ERROR_REDIRECT


async def test_garbage_token_rejected(client):
    # Garbage and absent tokens both land on the same uniform error redirect —
    # a mangled copy-paste gets the expired-link screen, not a JSON error.
    assert (await _verify(client, "/auth/verify?token=not-a-real-token")) == ERROR_REDIRECT
    assert (await _verify(client, "/auth/verify")) == ERROR_REDIRECT


async def test_new_link_invalidates_outstanding_one(client, capsys):
    first = await _capture_link(client, capsys, "again@example.com")
    second = await _capture_link(client, capsys, "again@example.com")
    assert (await _verify(client, first)) == ERROR_REDIRECT
    assert TOKEN_REDIRECT_RE.match(await _verify(client, second))


async def test_unknown_and_known_email_responses_byte_identical(client, capsys):
    # Establish a known account first.
    await _sign_in(client, capsys, "known@example.com")

    known = await _request_link(client, "known@example.com")
    unknown = await _request_link(client, "nobody-here@example.com")
    assert known.status_code == unknown.status_code == 202
    # Byte-identical, not merely equivalent — and no send-status field may ever
    # be added: failure would uniquely mean "this address exists" (enumeration
    # oracle, transactional-email standard v1.0.0). THE PIN MOVED at CK-115,
    # with its reason: every 202 carries the id of its own record, whoever
    # asked, so the one key is put aside and the rest is compared as before.
    assert without_request_id(known) == without_request_id(unknown)
    assert known.json()["request_id"] != unknown.json()["request_id"]


async def test_send_failure_degrades_and_body_unchanged(client, capsys, monkeypatch):
    # Provider mode with no key configured: every send fails, yet the endpoint
    # still answers the canonical 202 — a send failure degrades, never raises,
    # and never surfaces in the response. THE PIN MOVED at CK-100, with its
    # reason: this sent to console@example.com, and since CK-100 a reserved
    # address never reaches the provider (its message prints in console form
    # in either mode), so the failing send is now an address outside the
    # reserved set — which, holding no account or invitation, is sent the
    # invite-only note. Nothing leaves: with no key the adapter refuses before
    # any request, and urlopen is made to fail the test if it is reached.
    def _no_network(*args, **kwargs):
        raise AssertionError("a request left the test")

    monkeypatch.setattr(email_service.urllib.request, "urlopen", _no_network)
    monkeypatch.setattr(settings, "email_mode", "provider")
    baseline = await _request_link(client, "nobody-yet@kinmail.net")
    monkeypatch.undo()
    reference = await _request_link(client, "console2@example.com")
    assert baseline.status_code == reference.status_code == 202
    # But for its record's own id, there for everyone (CK-115).
    assert without_request_id(baseline) == without_request_id(reference)
    assert "provider-mode send failed" in capsys.readouterr().out


async def test_revoked_session_rejected(client, capsys):
    jwt = await _sign_in(client, capsys, "leaver@example.com")
    headers = {"Authorization": f"Bearer {jwt}"}
    assert (await client.get("/auth/me", headers=headers)).status_code == 200
    assert (await client.post("/auth/logout", headers=headers)).status_code == 204
    # The JWT signature is still valid — the revoked sessions row must reject it.
    assert (await client.get("/auth/me", headers=headers)).status_code == 401


async def test_rate_limit_trips(client):
    for _ in range(MAX_REQUESTS_PER_EMAIL):
        assert (await _request_link(client, "eager@example.com")).status_code == 202
    assert (await _request_link(client, "eager@example.com")).status_code == 429


async def test_request_link_requires_affirmative_tos(client, db_session_factory):
    # Absent and unchecked are both rejected before any token is minted — an
    # account must never be creatable from a request that carried no consent.
    absent = await client.post("/auth/request-link", json={"email": "keen@example.com"})
    unchecked = await client.post(
        "/auth/request-link",
        json={"email": "keen@example.com", "tos_accepted": False, "tos_version": 1},
    )
    assert absent.status_code == 422
    assert unchecked.status_code == 422
    async with db_session_factory() as db:
        assert (await db.scalar(select(func.count()).select_from(MagicLinkToken))) == 0


async def test_unknown_tos_version_rejected(client):
    # A version nothing has ever published: no text exists for it, so no
    # consent to it can be recorded. (The version one past the current — the
    # published terms' number — has its own test below, for its own reason.)
    response = await client.post(
        "/auth/request-link",
        json={"email": "keen@example.com", "tos_accepted": True, "tos_version": 99},
    )
    assert response.status_code == 422


async def test_a_new_account_signing_up_with_version_11_records_11(
    client, capsys, db_session_factory
):
    # CK-119.2: version 12 is the published Terms of Service and Privacy Policy
    # with a group's description (version 11 at CK-119 without it), and a
    # sign-up from the current bundle sends it. The acceptance row
    # carries what the person actually agreed to, never a hardcoded number.
    # THE PIN MOVED at CK-119.2, with its reason: this test read version 11 from
    # CK-119 until a group had a description someone invited is shown, and
    # version 12 replaced them (10 from CK-116, 9 from CK-115, 8 from CK-114, 7 from CK-112, 6 from CK-104, 5 from
    # CK-102, 4 from CK-100, 3 from CK-83b and 2 from CK-73.3 before that);
    # version 11 keeps its own test below, as the
    # stale-bundle case it now is.
    assert auth_api.TOS_VERSION == 12
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned@example.com", "tos_accepted": True, "tos_version": 12},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 12


async def test_a_sign_up_with_version_11_still_records_11_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-119.2 version 11 is the stale-bundle case 1 to 10 already were: a
    # browser on CK-119's bundle showed its user the published terms without a
    # group's description, so 11 is the TRUE record of what that person agreed
    # to, accepted and recorded as 11, never corrected up.
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-11@example.com", "tos_accepted": True, "tos_version": 11},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 11


async def test_a_sign_up_with_version_10_still_records_10_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-119 version 10 is the stale-bundle case 1 to 9 already were: a
    # browser on a bundle from CK-116 to CK-118 showed its user the published
    # terms without alerts, so 10 is the TRUE record of what that person agreed
    # to, accepted and recorded as 10, never corrected up (the validator keeps
    # `1 <= value <= TOS_VERSION`; the record's §3). Such an account is asked to
    # accept the current version after signing in (tests/test_terms_acceptance.py).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-10@example.com", "tos_accepted": True, "tos_version": 10},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 10


async def test_a_sign_up_with_version_9_still_records_9_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-116 version 9 is the stale-bundle case 1 to 8 already were: a
    # browser on a bundle from CK-115 or CK-115.1 showed its user the published
    # terms without past messages, so 9 is the TRUE record of what that person
    # agreed to, accepted and recorded as 9, never corrected up (the validator
    # keeps `1 <= value <= TOS_VERSION`; the record's §3). Such an account is
    # asked to accept the current version after signing in (tests/test_terms_acceptance.py).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-9@example.com", "tos_accepted": True, "tos_version": 9},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 9


async def test_a_sign_up_with_version_8_still_records_8_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-115 version 8 is the stale-bundle case 1 to 7 already were: a
    # browser on a bundle from CK-114 to CK-113.1 showed its user the published
    # terms without the sign-in code, so 8 is the TRUE record of what that
    # person agreed to, accepted and recorded as 8, never corrected up (the
    # validator keeps `1 <= value <= TOS_VERSION`; the record's §3). Such an
    # account is asked to accept the current version after signing in
    # (tests/test_terms_acceptance.py).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-8@example.com", "tos_accepted": True, "tos_version": 8},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 8


async def test_a_sign_up_with_version_7_still_records_7_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-114 version 7 is the stale-bundle case 1 to 6 already were: a
    # browser on a bundle from CK-112 to CK-113 showed its user the published
    # terms without the photo backup, so 7 is the TRUE record of what that
    # person agreed to, accepted and recorded as 7, never corrected up (the
    # validator keeps `1 <= value <= TOS_VERSION`; the record's §3). Such an
    # account is asked to accept the current version after signing in
    # (tests/test_terms_acceptance.py).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-7@example.com", "tos_accepted": True, "tos_version": 7},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 7


async def test_a_sign_up_with_version_6_still_records_6_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-112 version 6 is the stale-bundle case versions 1 to 5 already
    # were: a browser on a bundle from CK-104 to CK-111 showed its user the
    # private test notice's version 6, so 6 is the TRUE record of what that
    # person agreed to, accepted and recorded as 6, never corrected up (the
    # validator keeps `1 <= value <= TOS_VERSION`; the record's §3). Since
    # CK-112 such an account is asked to accept the current version after signing in
    # (tests/test_terms_acceptance.py).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-6@example.com", "tos_accepted": True, "tos_version": 6},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 6


async def test_a_sign_up_with_version_5_still_records_5_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-104 version 5 is the stale-bundle case versions 1 to 4 already
    # were: a browser on CK-102's or CK-103's bundle showed its user version
    # 5's text — no word on reading places or typing — so 5 is the TRUE record
    # of what that person agreed to, accepted and recorded as 5, never
    # corrected up (the validator keeps `1 <= value <= TOS_VERSION`; the
    # record's §3).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-5@example.com", "tos_accepted": True, "tos_version": 5},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 5


async def test_a_sign_up_with_version_4_still_records_4_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-102 version 4 is the stale-bundle case versions 1 to 3 already
    # were: a browser on CK-100's or CK-101's bundle showed its user version
    # 4's text — no word on the chat — so 4 is the TRUE record of what that
    # person agreed to, accepted and recorded as 4, never corrected up (the
    # validator keeps `1 <= value <= TOS_VERSION`; the record's §3).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-4@example.com", "tos_accepted": True, "tos_version": 4},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 4


async def test_a_sign_up_with_version_3_still_records_3_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-100 version 3 is the stale-bundle case versions 1 and 2
    # already were: a browser on CK-83b's bundle showed its user version 3's
    # text, so 3 is the TRUE record of what that person agreed to, accepted
    # and recorded as 3, never corrected up (the validator keeps
    # `1 <= value <= TOS_VERSION`; the record's §3).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-3@example.com", "tos_accepted": True, "tos_version": 3},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 3


async def test_a_sign_up_with_version_2_still_records_2_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # Since CK-83b version 2 is the stale-bundle case version 1 already was: a
    # browser on CK-73.3's bundle showed its user version 2's text — every
    # sentence of it, and no word on covers — so 2 is the TRUE record of what
    # that person agreed to, accepted and recorded as 2, never corrected up
    # (the validator keeps `1 <= value <= TOS_VERSION`; the record's §3).
    response = await client.post(
        "/auth/request-link",
        json={"email": "versioned-2@example.com", "tos_accepted": True, "tos_version": 2},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 2


async def test_a_sign_up_with_version_1_still_records_1_the_stale_bundle_case(
    client, capsys, db_session_factory
):
    # The validator stays `1 <= value <= TOS_VERSION`, so version 1 is still
    # accepted and still RECORDED AS 1. A browser running the old bundle (the
    # PWA keeps it until its update notice is taken) showed its user version
    # 1's text, so 1 is the TRUE record of what that person agreed to — not a
    # stale one to be corrected up to 2. Narrowing the validator, or recording
    # TOS_VERSION instead of the value sent, would each falsify the row
    # (decisions/2026-08-31-private-alpha-scope.md §3, as amended 2026-10-19).
    response = await client.post(
        "/auth/request-link",
        json={"email": "old-bundle@example.com", "tos_accepted": True, "tos_version": 1},
    )
    assert response.status_code == 202
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    assert TOKEN_REDIRECT_RE.match(await _verify(client, match.group(0)))
    async with db_session_factory() as db:
        acceptance = (await db.execute(select(TosAcceptance))).scalars().one()
        assert acceptance.version == 1


async def test_version_13_is_refused_no_text_stands_behind_it(
    client, db_session_factory
):
    # The pin moved at CK-119.2 with its reason: this test refused 12 from
    # CK-119 until CK-119.2 published version 12 (11 from CK-116, 10 from CK-115, 9 from CK-114,
    # 8 from CK-112, 7 from CK-104, 6 from CK-102, 5 from CK-100, 4 from CK-83b
    # and 3 before it). 13 names no text,
    # so an acceptance of it would be consent to nothing. Refused before any
    # token is minted, exactly as any unknown version is; the phase that
    # publishes the next version raises TOS_VERSION and this test moves to 14
    # with it.
    response = await client.post(
        "/auth/request-link",
        json={"email": "early@example.com", "tos_accepted": True, "tos_version": 13},
    )
    assert response.status_code == 422
    async with db_session_factory() as db:
        assert (await db.scalar(select(func.count()).select_from(MagicLinkToken))) == 0


async def test_pre_ck6_token_cannot_create_account(client, capsys, db_session_factory):
    # A token minted before CK-6 (tos_version NULL) recorded no consent, so it
    # must never create an account — that would be the assumed-consent bug back.
    link = await _capture_link(client, capsys, "grandfathered@example.com")
    async with db_session_factory() as db:
        row = (await db.execute(select(MagicLinkToken))).scalars().one()
        row.tos_version = None
        await db.commit()
    assert (await _verify(client, link)) == ERROR_REDIRECT
    async with db_session_factory() as db:
        assert (await db.scalar(select(func.count()).select_from(Person))) == 0


async def test_tokens_stored_hashed_only(client, capsys, db_session_factory):
    link = await _capture_link(client, capsys, "hashed@example.com")
    raw_token = link.split("token=", 1)[1]
    async with db_session_factory() as db:
        row = (await db.execute(select(MagicLinkToken))).scalars().one()
        assert row.token_hash != raw_token
        assert raw_token not in row.token_hash
        assert re.fullmatch(r"[0-9a-f]{64}", row.token_hash)


async def test_forwarded_client_ip_recorded_not_proxy_peer(capsys, db_session_factory):
    # On Render the socket peer is always the load balancer; the real client
    # arrives in X-Forwarded-For. This wraps the app in the exact middleware
    # uvicorn applies when render.yaml's start command passes
    # --proxy-headers --forwarded-allow-ips="*", and asserts the recorded IPs
    # are the forwarded client, not the immediate peer.
    forwarded_ip = "203.0.113.9"
    proxy_peer = "10.210.4.7"
    transport = ASGITransport(
        app=ProxyHeadersMiddleware(app, trusted_hosts="*"),
        client=(proxy_peer, 51234),
    )
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"X-Forwarded-For": forwarded_ip},
    ) as forwarded:
        response = await forwarded.post(
            "/auth/request-link",
            json={"email": "behind-proxy@example.com", "tos_accepted": True, "tos_version": 1},
        )
        assert response.status_code == 202
        match = LINK_RE.search(capsys.readouterr().out)
        assert match, "no magic link in console output"
        assert (await forwarded.get(match.group(0))).status_code == 302

    async with db_session_factory() as db:
        token_row = (await db.execute(select(MagicLinkToken))).scalars().one()
        assert str(token_row.requested_ip) == forwarded_ip
        tos_row = (await db.execute(select(TosAcceptance))).scalars().one()
        assert str(tos_row.accepted_ip) == forwarded_ip


def test_render_start_command_trusts_proxy_headers():
    # Config pin: the middleware test above proves the mechanism, but only
    # these flags in render.yaml make it real on the deployed service — and
    # they are exactly the kind of flag a future tidy-up deletes. Without
    # them uvicorn trusts only 127.0.0.1 and every deployed request records
    # Render's load balancer as the client.
    render_yaml = (REPO_ROOT / "render.yaml").read_text(encoding="utf-8")
    start_line = next(
        line for line in render_yaml.splitlines() if "startCommand:" in line
    )
    assert "--proxy-headers" in start_line
    assert '--forwarded-allow-ips="*"' in start_line


def test_provider_request_sends_real_user_agent(monkeypatch):
    # Cloudflare fronts the provider API and answers stdlib default agents with
    # 403 / error code 1010, silently — the header is load-bearing. urllib
    # capitalizes stored header names, so it reads back as "User-agent";
    # asserting on get_header("User-Agent") would return None and could pass a
    # badly written assertion vacuously.
    monkeypatch.setattr(settings, "email_api_key", "test-key")
    monkeypatch.setattr(settings, "email_from", "keep@example.com")
    request = email_service.build_provider_request(
        to="someone@example.com", subject="s", body="b"
    )
    user_agent = request.get_header("User-agent")
    assert user_agent is not None
    assert user_agent == f"covey-keep-api/{__version__}"

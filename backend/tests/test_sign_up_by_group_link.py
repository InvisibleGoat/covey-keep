"""CK-111 — a group's live link lets a new person sign up (THE DESIGN B;
Steven's decision 1.379.0: *an address arriving through a live group link may
make an account; joining still waits for an admin's or a co-admin's yes*).

`POST /auth/request-link` takes an optional `group_link_token`, read only for
an address with no account, no live invitation and not reserved. A LIVE link
— its MAC checks, its row exists, it is not revoked and has not run out, the
one test both routers call — admits the address: a sign-in link is sent, and
the token row records THE LINK'S ID, NEVER THE TOKEN. Anything else is not
admitted: the invite-only note, never a refusal and never a different
answer. `GET /auth/verify` asks again: a link turned off or run out since the
request makes nobody. Signing up joins nothing; the request to join is the
link page's press, and it waits for a yes.

Every new address that must NOT be exempt is at `kinmail.net`, outside the
reserved set; the admin is on `example.com`, reserved, as every other test's
throwaway is. Nothing leaves: the suite runs in console mode.
"""

import logging
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, update

from app.api import auth as auth_api
from app.models import GroupJoinRequest, GroupLink, MagicLinkToken, Membership, Person, TosAcceptance
from tests.test_auth import ERROR_REDIRECT, LINK_RE, TOKEN_REDIRECT_RE, _verify, without_request_id
from tests.test_gatherings import _signed_in_headers
from tests.test_group_links import _join, _make, _revoke, _token_of
from tests.test_groups import _create as _create_group
from tests.test_sign_up_by_invitation import INVITE_ONLY_SUBJECT, _now, _same_headers

ADMIN = "admin@example.com"
NEWCOMER = "nan.newcomer@kinmail.net"
OTHER = "otto.other@kinmail.net"


async def _ask(client, capsys, address: str, token=None, *, omit: bool = False):
    """One sign-in request carrying `group_link_token`; the response and what
    it printed."""
    capsys.readouterr()
    # The current bundle's version (CK-112; a literal 6 until then): an account
    # made with an older one is asked to accept the current terms before any
    # route behind a session serves it, the group's link among them.
    body = {"email": address, "tos_accepted": True, "tos_version": auth_api.TOS_VERSION}
    if not omit:
        body["group_link_token"] = token
    response = await client.post("/auth/request-link", json=body)
    return response, capsys.readouterr().out


async def _group_with_link(client, capsys) -> tuple[dict, str, str]:
    headers = await _signed_in_headers(client, capsys, ADMIN)
    group = await _create_group(client, headers)
    made = await _make(client, headers, group["id"])
    assert made.status_code == 201, made.text
    return headers, group["id"], _token_of(made.json())


async def _token_rows(db_session_factory, address: str) -> list[MagicLinkToken]:
    async with db_session_factory() as db:
        return list(
            (
                await db.execute(
                    select(MagicLinkToken).where(MagicLinkToken.email == address).order_by(MagicLinkToken.created_at)
                )
            ).scalars()
        )


async def _people(db_session_factory) -> int:
    async with db_session_factory() as db:
        return await db.scalar(select(func.count()).select_from(Person))


# --- asking for a link ------------------------------------------------------------------


async def test_a_new_address_through_a_live_link_is_sent_a_link_and_its_row_names_the_link(
    client, capsys, db_session_factory
):
    _, group_id, token = await _group_with_link(client, capsys)
    response, out = await _ask(client, capsys, NEWCOMER, token)
    assert response.status_code == 202
    assert LINK_RE.search(out), out
    assert INVITE_ONLY_SUBJECT not in out
    (row,) = await _token_rows(db_session_factory, NEWCOMER)
    link_id = UUID(token.split(".", 1)[0])
    assert row.group_link_id == link_id
    # The link's id, never the token: no column of the row holds it.
    async with db_session_factory() as db:
        values = (await db.execute(text("SELECT * FROM magic_link_tokens WHERE email = :e"), {"e": NEWCOMER})).one()
    assert not any(token in str(value) for value in values)
    assert not any(token.split(".", 1)[1] in str(value) for value in values)


async def test_through_a_run_out_revoked_or_forged_link_the_new_address_is_sent_the_note(
    client, capsys, db_session_factory
):
    headers, group_id, token = await _group_with_link(client, capsys)
    link_id = token.split(".", 1)[0]
    forged = (
        f"{link_id}.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",  # a MAC that does not verify
        f"{uuid4()}.{token.split('.', 1)[1]}",  # another id under this MAC
        "not-a-token",
        "",
        None,
    )
    for bad in forged:
        response, out = await _ask(client, capsys, NEWCOMER, bad)
        assert response.status_code == 202, (bad, response.text)
        assert INVITE_ONLY_SUBJECT in out and not LINK_RE.search(out), bad
        await _clear_tokens(db_session_factory, NEWCOMER)

    # Run out: the link's time is past.
    async with db_session_factory() as db:
        await db.execute(update(GroupLink).where(GroupLink.id == UUID(link_id)).values(expires_at=_now() - timedelta(seconds=1)))
        await db.commit()
    response, out = await _ask(client, capsys, NEWCOMER, token)
    assert INVITE_ONLY_SUBJECT in out and not LINK_RE.search(out)
    await _clear_tokens(db_session_factory, NEWCOMER)

    # Revoked: a new link made, then that one turned off.
    made = await _make(client, headers, group_id)
    second = _token_of(made.json())
    assert (await _revoke(client, headers, group_id)).status_code == 204
    response, out = await _ask(client, capsys, NEWCOMER, second)
    assert INVITE_ONLY_SUBJECT in out and not LINK_RE.search(out)
    for row in await _token_rows(db_session_factory, NEWCOMER):
        assert row.group_link_id is None
    assert await _people(db_session_factory) == 1


async def _clear_tokens(db_session_factory, address: str) -> None:
    # The per-address rate limit counts every row in the window; a test that
    # asks many times clears its own rows between asks.
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM magic_link_tokens WHERE email = :e"), {"e": address})
        await db.commit()


async def test_a_token_longer_than_200_characters_is_a_422_at_its_field(client, capsys):
    response, out = await _ask(client, capsys, NEWCOMER, "a" * 201)
    assert response.status_code == 422
    assert [entry["loc"] for entry in response.json()["detail"]] == [["body", "group_link_token"]]
    assert "aaaa" not in response.text
    response, _ = await _ask(client, capsys, NEWCOMER, "a" * 200)
    assert response.status_code == 202


async def test_the_202_is_byte_identical_across_every_new_case(client, capsys, db_session_factory):
    headers, group_id, token = await _group_with_link(client, capsys)
    live, _ = await _ask(client, capsys, NEWCOMER, token)
    forged, _ = await _ask(client, capsys, OTHER, token[:-2] + "xx")
    absent, _ = await _ask(client, capsys, "third@kinmail.net", omit=True)
    null, _ = await _ask(client, capsys, "fourth@kinmail.net", None)
    reserved, _ = await _ask(client, capsys, "throwaway@example.com", token)
    account, _ = await _ask(client, capsys, ADMIN, token)
    answers = (live, forged, absent, null, reserved, account)
    assert {a.status_code for a in answers} == {202}
    # But for each record's own id, there for everyone (CK-115).
    assert len({without_request_id(a) for a in answers}) == 1
    assert all(_same_headers(a) == _same_headers(live) for a in answers)


async def test_the_link_is_remembered_for_an_address_admitted_on_its_own_too(client, capsys, db_session_factory):
    """MOVED AT CK-119.2, with its reason: the link was read only for an
    address admitted no other way, so someone with an account who came from a
    group's link and finished in another browser lost it. It admits nobody
    who was admitted already; the sign-in remembers where they were going."""
    _, group_id, token = await _group_with_link(client, capsys)
    for address in (ADMIN, "throwaway@example.com"):
        response, out = await _ask(client, capsys, address, token)
        assert LINK_RE.search(out)
        rows = await _token_rows(db_session_factory, address)
        assert rows[-1].group_link_id == UUID(token.split(".", 1)[0]), address


async def test_no_token_reaches_any_log_record(client, capsys, caplog, db_session_factory):
    caplog.set_level(logging.DEBUG)
    _, group_id, token = await _group_with_link(client, capsys)
    caplog.clear()
    capsys.readouterr()
    response, out = await _ask(client, capsys, NEWCOMER, token)
    link = LINK_RE.search(out).group(0)
    await _verify(client, link)
    mac = token.split(".", 1)[1]
    for record in caplog.records:
        assert mac not in record.getMessage()
        assert mac not in str(record.args)
    assert mac not in caplog.text
    assert mac not in out


# --- opening the link -------------------------------------------------------------------


async def test_verify_makes_the_account_while_the_link_is_live_and_signing_up_joins_nothing(
    client, capsys, db_session_factory
):
    admin, group_id, token = await _group_with_link(client, capsys)
    _, out = await _ask(client, capsys, NEWCOMER, token)
    location = await _verify(client, LINK_RE.search(out).group(0))
    assert TOKEN_REDIRECT_RE.match(location), location
    async with db_session_factory() as db:
        person = (await db.execute(select(Person).where(Person.email == NEWCOMER))).scalar_one()
        assert await db.scalar(select(func.count()).select_from(TosAcceptance).where(TosAcceptance.person_id == person.id)) == 1
        assert await db.scalar(select(func.count()).select_from(Membership).where(Membership.person_id == person.id)) == 0
        assert await db.scalar(select(func.count()).select_from(GroupJoinRequest)) == 0
    # The request to join is the page's press, and it waits for the yes.
    newcomer = {"Authorization": f"Bearer {location.split('#token=', 1)[1]}"}
    joined = await _join(client, newcomer, token)
    assert joined.json() == {"status": "requested", "group_id": None}


async def test_a_link_turned_off_between_the_request_and_the_opening_makes_nobody(
    client, capsys, db_session_factory
):
    admin, group_id, token = await _group_with_link(client, capsys)
    _, out = await _ask(client, capsys, NEWCOMER, token)
    before = await _people(db_session_factory)
    assert (await _revoke(client, admin, group_id)).status_code == 204
    assert await _verify(client, LINK_RE.search(out).group(0)) == ERROR_REDIRECT
    assert await _people(db_session_factory) == before
    # Nothing written: the token row is as it was, unspent.
    (row,) = await _token_rows(db_session_factory, NEWCOMER)
    assert row.consumed_at is None


async def test_a_link_run_out_between_the_request_and_the_opening_makes_nobody(
    client, capsys, db_session_factory
):
    admin, group_id, token = await _group_with_link(client, capsys)
    _, out = await _ask(client, capsys, NEWCOMER, token)
    async with db_session_factory() as db:
        await db.execute(
            update(GroupLink).where(GroupLink.id == UUID(token.split(".", 1)[0])).values(expires_at=_now() - timedelta(seconds=1))
        )
        await db.commit()
    assert await _verify(client, LINK_RE.search(out).group(0)) == ERROR_REDIRECT
    assert await _people(db_session_factory) == 1

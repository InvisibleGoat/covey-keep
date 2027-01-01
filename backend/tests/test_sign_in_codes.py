"""CK-115 — a 6-digit code beside every sign-in link (THE DESIGN A to E;
Steven's answers of 2026-12-22: Q1 (a), five wrong codes stop the code and
not the link; Q2, the words as drafted).

Every sign-in email carries a link and a code, one record with two ways to
use it, and only one of them works, once. The values under test:

- THE CODE is six digits, made for every request, refused ones included, and
  stored only as an HMAC under the session secret over the record's id and the
  code: a plain hash of six digits is reversed in a second.
- `POST /auth/request-link` answers one key more, `request_id`, for whoever
  asked: it ties a code to the browser that asked, and says nothing about the
  address.
- `POST /auth/verify-code` TAKES THE TRY FIRST — one guarded UPDATE, committed
  before anything is compared — so requests at once never get a sixth, and no
  later refusal gives one back. A right code takes the link's own path, one
  function, so a code and its link used at once give one session.
- THE DAY'S LIMIT, ten wrong codes for one address in 24 hours, in the API's
  memory alone and keyed on a hash of the address.
- No answer depends on whether the address has an account, and no code is in
  a log record, a refusal or a subject line.

Every race here is staged, never timed (tests/test_race_backstops.py). An
address that must not be exempt is at `kinmail.net`, outside the reserved set.
"""

import asyncio
import hashlib
import inspect
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.sql import Update

from app.api import auth as auth_api
from app.brand import PRODUCT_NAME
from app.config import settings
from app.models import GatheringInvitationPending, MagicLinkToken, Person, Session, TosAcceptance
from app.security import hash_token, sign_in_code_hash
from app.services import code_limit
from tests.test_auth import ERROR_REDIRECT, LINK_RE, TOKEN_REDIRECT_RE, _verify
from tests.test_chat_schema import _planted_many
from tests.test_destruction import _verifier
from tests.test_email_mode import _payload, provider  # noqa: F401 — the fixture
from tests.test_first_account import _invitations, _no_invitations_left, _plant_invitation  # noqa: F401
from tests.test_gatherings import _signed_in_headers
from tests.test_group_links import _revoke
from tests.test_group_membership import VERIFIER_TOTAL
from tests.test_invitations import _invite_token as _invite_to_gathering
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture
from tests.test_race_backstops import _sql, _stage
from tests.test_sign_up_by_group_link import _group_with_link
from tests.test_sign_up_by_invitation import (
    INVITE_ONLY_BODY,
    INVITE_ONLY_SUBJECT,
    _host_and_gathering,
    _same_headers,
)

CODE_RE = re.compile(r"sign-in code is ([0-9]{6})\n")
ACCOUNT = "pat@example.com"
SAM = "sam@example.com"
AUNT = "aunt.may@kinmail.net"
NAN = "nan@kinmail.net"
STRANGER = "stranger@kinmail.net"
DAY = 24 * 60 * 60


class Clock:
    """A monotonic clock a test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Every test starts with an empty day's store, on a clock it can move."""
    moved = Clock()
    monkeypatch.setattr(code_limit, "store", code_limit.CodeLimit(moved))
    return moved


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _ask(client, capsys, address: str, *, version: int | None = None, link_token: str | None = None):
    """One sign-in request: the response, and what it printed."""
    capsys.readouterr()
    body = {"email": address, "tos_accepted": True, "tos_version": version or auth_api.TOS_VERSION}
    if link_token is not None:
        body["group_link_token"] = link_token
    response = await client.post("/auth/request-link", json=body)
    assert response.status_code == 202, response.text
    return response, capsys.readouterr().out


async def _code_for(client, capsys, address: str, **kwargs) -> tuple[str, str, str]:
    """A sign-in email's three parts: the request's id, the code and the link."""
    response, out = await _ask(client, capsys, address, **kwargs)
    code, link = CODE_RE.search(out), LINK_RE.search(out)
    assert code and link, out
    return response.json()["request_id"], code.group(1), link.group(0)


async def _try(client, request_id: str, code: str):
    return await client.post("/auth/verify-code", json={"request_id": request_id, "code": code})


def _wrong(code: str, by: int = 1) -> str:
    return f"{(int(code) + by) % 10**6:06d}"


def _refused(response, code: str) -> bool:
    return response.status_code == 409 and response.json()["detail"]["code"] == code


async def _row(db_session_factory, request_id: str) -> MagicLinkToken:
    async with db_session_factory() as db:
        return await db.get(MagicLinkToken, UUID(request_id))


async def _count(db_session_factory, model) -> int:
    async with db_session_factory() as db:
        return await db.scalar(select(func.count()).select_from(model))


async def _is_signed_in_as(client, response, address: str) -> None:
    assert response.status_code == 200, response.text
    # The passkey route's shape, and nothing beside the token.
    assert list(response.json()) == ["token"]
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {response.json()['token']}"})
    assert me.status_code == 200 and me.json()["email"] == address


# --- the email and the 202 ---------------------------------------------------------------


async def test_the_email_word_for_word_the_code_on_the_first_line_and_never_in_the_subject(client, capsys):
    _, out = await _ask(client, capsys, ACCOUNT)
    code, link = CODE_RE.search(out).group(1), LINK_RE.search(out).group(0)
    assert out == (
        f"[email] console-mode send ok to={ACCOUNT} subject='Your {PRODUCT_NAME} sign-in code'\n"
        f"Your {PRODUCT_NAME} sign-in code is {code}\n\n"
        "Type it on the page where you asked to sign in. Or open this link:\n\n"
        f"{link}\n\n"
        "The code and the link work for 15 minutes, and only one of them works, once. "
        f"Don't give the code to anyone. {PRODUCT_NAME} will never ask you for it. "
        "If you didn't ask to sign in, you can ignore this email.\n"
    )


async def test_the_code_is_never_in_the_subject_the_provider_is_sent(
    client, capsys, db_session_factory, provider  # noqa: F811
):
    await _plant_invitation(db_session_factory, AUNT)
    await _ask(client, capsys, AUNT)
    [sent] = [_payload(request) for request in provider.requests]
    assert sent["subject"] == f"Your {PRODUCT_NAME} sign-in code"
    code = CODE_RE.search(sent["text"]).group(1)
    assert sent["text"].splitlines()[0] == f"Your {PRODUCT_NAME} sign-in code is {code}"


async def test_the_invite_only_note_carries_no_code_and_its_record_has_one_all_the_same(
    client, capsys, db_session_factory
):
    response, out = await _ask(client, capsys, STRANGER)
    assert out == f"[email] console-mode send ok to={STRANGER} subject={INVITE_ONLY_SUBJECT!r}\n{INVITE_ONLY_BODY}\n"
    assert not re.search(r"[0-9]{6}", out)
    # Made for every request, so a refused address's record is every record.
    row = await _row(db_session_factory, response.json()["request_id"])
    assert row.email == STRANGER and re.fullmatch(r"[0-9a-f]{64}", row.code_hash)
    assert row.code_attempts == 0


async def test_the_202_has_the_same_keys_for_every_kind_of_address(client, capsys, db_session_factory):
    await _signed_in_headers(client, capsys, ACCOUNT)
    await _plant_invitation(db_session_factory, AUNT)
    _, _, token = await _group_with_link(client, capsys)
    answers = {
        "an account": (await _ask(client, capsys, ACCOUNT))[0],
        "an invitation": (await _ask(client, capsys, AUNT))[0],
        "a group's live link": (await _ask(client, capsys, NAN, link_token=token))[0],
        "a reserved address": (await _ask(client, capsys, "throwaway@example.com"))[0],
        "nobody": (await _ask(client, capsys, STRANGER))[0],
    }
    ids = set()
    for who, answer in answers.items():
        body = answer.json()
        assert list(body) == ["detail", "request_id"], who
        assert body["detail"] == "If that address can receive email, a sign-in link is on its way.", who
        # The record's own id, whoever asked.
        assert body["request_id"] == str(UUID(body["request_id"])), who
        assert (await _row(db_session_factory, body["request_id"])) is not None, who
        ids.add(body["request_id"])
        assert _same_headers(answer) == _same_headers(answers["nobody"]), who
        assert len(answer.content) == len(answers["nobody"].content), who
    assert len(ids) == len(answers)


async def test_a_code_keeps_its_leading_zeros(client, capsys, monkeypatch):
    asked = []
    monkeypatch.setattr(auth_api.secrets, "randbelow", lambda n: asked.append(n) or 417)
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    assert (asked, code) == ([10**6], "000417")
    assert _refused(await _try(client, request_id, "417000"), "wrong_code")
    await _is_signed_in_as(client, await _try(client, request_id, "000417"), ACCOUNT)


# --- how a code is stored ----------------------------------------------------------------


async def test_the_stored_hash_is_keyed_and_the_same_code_on_two_records_differs(
    client, capsys, db_session_factory, monkeypatch
):
    monkeypatch.setattr(auth_api.secrets, "randbelow", lambda n: 271828)
    first, code, _ = await _code_for(client, capsys, ACCOUNT)
    second, again, _ = await _code_for(client, capsys, SAM)
    assert code == again == "271828"
    one, two = await _row(db_session_factory, first), await _row(db_session_factory, second)
    assert one.code_hash != two.code_hash
    for row in (one, two):
        assert row.code_hash == sign_in_code_hash(row.id, code, settings.session_secret)
        assert row.code_hash != sign_in_code_hash(row.id, code, "another secret")
        # What anyone holding the table could work out without the secret.
        for plain in (code, f"{row.id}{code}", f"{row.id.hex}{code}", f"{code}{row.id}"):
            assert row.code_hash != hashlib.sha256(plain.encode()).hexdigest()
        assert row.code_hash != hashlib.sha256(row.id.bytes + code.encode()).hexdigest()
    async with db_session_factory() as db:
        values = (await db.execute(text("SELECT * FROM magic_link_tokens WHERE id = :i"), {"i": one.id})).one()
    assert code not in {str(value) for value in values}


# --- a right code signs in, by the link's own path ---------------------------------------


async def test_a_right_code_signs_in_a_reserved_address_and_makes_its_account(client, capsys, db_session_factory):
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    response = await _try(client, request_id, code)
    async with db_session_factory() as db:
        [accepted] = (await db.scalars(select(TosAcceptance))).all()
        [session] = (await db.scalars(select(Session))).all()
    await _is_signed_in_as(client, response, ACCOUNT)
    assert (await _row(db_session_factory, request_id)).consumed_at is not None
    assert accepted.version == auth_api.TOS_VERSION
    assert session.expires_at - session.issued_at == timedelta(days=90)


async def test_a_right_code_signs_in_an_account_that_exists_and_makes_no_second(client, capsys, db_session_factory):
    await _signed_in_headers(client, capsys, ACCOUNT)
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    await _is_signed_in_as(client, await _try(client, request_id, code), ACCOUNT)
    assert await _count(db_session_factory, Person) == 1
    assert await _count(db_session_factory, TosAcceptance) == 1
    assert await _count(db_session_factory, Session) == 2


async def test_a_right_code_makes_the_account_of_an_invited_address(client, capsys):
    headers, gathering_id = await _host_and_gathering(client, capsys)
    await _invite_to_gathering(client, capsys, headers, gathering_id, AUNT)
    request_id, code, _ = await _code_for(client, capsys, AUNT)
    await _is_signed_in_as(client, await _try(client, request_id, code), AUNT)


async def test_a_right_code_makes_the_account_of_an_address_a_groups_live_link_admitted(client, capsys):
    _, _, token = await _group_with_link(client, capsys)
    request_id, code, _ = await _code_for(client, capsys, NAN, link_token=token)
    await _is_signed_in_as(client, await _try(client, request_id, code), NAN)


async def test_a_right_code_spends_the_first_accounts_invitation(client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, AUNT)
    request_id, code, _ = await _code_for(client, capsys, AUNT)
    assert [row.consumed_at for row in await _invitations(db_session_factory)] == [None]
    await _is_signed_in_as(client, await _try(client, request_id, code), AUNT)
    [invitation] = await _invitations(db_session_factory)
    assert invitation.consumed_at is not None


async def test_newer_terms_are_recorded_once_by_a_code_and_older_never(client, capsys, db_session_factory):
    current = auth_api.TOS_VERSION
    for asked, held in (
        (current - 1, [current - 1]),
        (current, [current - 1, current]),
        (current, [current - 1, current]),
        (current - 1, [current - 1, current]),
    ):
        request_id, code, _ = await _code_for(client, capsys, ACCOUNT, version=asked)
        await _is_signed_in_as(client, await _try(client, request_id, code), ACCOUNT)
        async with db_session_factory() as db:
            assert sorted(await db.scalars(select(TosAcceptance.version))) == held


# --- one record, used once ---------------------------------------------------------------


async def test_a_code_used_ends_its_link_and_a_link_used_ends_its_code(client, capsys, db_session_factory):
    request_id, code, link = await _code_for(client, capsys, ACCOUNT)
    await _is_signed_in_as(client, await _try(client, request_id, code), ACCOUNT)
    assert await _verify(client, link) == ERROR_REDIRECT
    assert _refused(await _try(client, request_id, code), "code_expired")

    request_id, code, link = await _code_for(client, capsys, ACCOUNT)
    assert TOKEN_REDIRECT_RE.match(await _verify(client, link))
    assert _refused(await _try(client, request_id, code), "code_expired")
    assert await _count(db_session_factory, Session) == 2


def _the_consume(statement) -> bool:
    """The guarded UPDATE that spends the record — not the try's, which sets
    `code_attempts`, nor the supersession's, which sets `expires_at`."""
    return (
        isinstance(statement, Update)
        and statement.table.name == "magic_link_tokens"
        and "SET consumed_at" in _sql(statement)
    )


async def test_a_code_and_its_link_at_once_give_one_session_the_link_first(
    client, capsys, db_session_factory, monkeypatch
):
    """The link is opened whole after the code's try is taken and compared,
    and before the code's consume: the consume finds the record spent."""
    await _signed_in_headers(client, capsys, ACCOUNT)
    request_id, code, link = await _code_for(client, capsys, ACCOUNT)
    opened: list[str] = []

    async def the_link() -> None:
        opened.append(await _verify(client, link))

    staged = _stage(monkeypatch, when=_the_consume, competitor=the_link, before=True)
    response = await _try(client, request_id, code)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert TOKEN_REDIRECT_RE.match(opened[0])
    assert _refused(response, "code_expired"), response.text
    assert await _count(db_session_factory, Session) == 2  # the first sign-in's, and one


async def test_a_code_and_its_link_at_once_give_one_session_the_code_first(
    client, capsys, db_session_factory, monkeypatch
):
    await _signed_in_headers(client, capsys, ACCOUNT)
    request_id, code, link = await _code_for(client, capsys, ACCOUNT)
    typed = []

    async def the_code() -> None:
        typed.append(await _try(client, request_id, code))

    staged = _stage(monkeypatch, when=_the_consume, competitor=the_code, before=True)
    location = await _verify(client, link)
    assert staged["fired"], "the race was not staged — the hook never fired"
    await _is_signed_in_as(client, typed[0], ACCOUNT)
    assert location == ERROR_REDIRECT
    assert await _count(db_session_factory, Session) == 2


# --- the tries ---------------------------------------------------------------------------


async def test_five_wrong_tries_then_the_right_code_is_refused_and_the_link_still_works(
    client, capsys, db_session_factory
):
    request_id, code, link = await _code_for(client, capsys, ACCOUNT)
    for n in range(1, 6):
        assert _refused(await _try(client, request_id, _wrong(code, n)), "wrong_code"), n
        assert (await _row(db_session_factory, request_id)).code_attempts == n
    for typed in (code, _wrong(code)):
        assert _refused(await _try(client, request_id, typed), "code_locked")
    row = await _row(db_session_factory, request_id)
    assert (row.code_attempts, row.consumed_at) == (5, None)
    # Q1 (a): the lock is the code's alone.
    assert TOKEN_REDIRECT_RE.match(await _verify(client, link))
    # And once the link has signed in, the code is a used one.
    assert _refused(await _try(client, request_id, code), "code_expired")


async def test_the_fifth_try_right_signs_in(client, capsys):
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    for n in range(1, 5):
        assert _refused(await _try(client, request_id, _wrong(code, n)), "wrong_code")
    await _is_signed_in_as(client, await _try(client, request_id, code), ACCOUNT)


async def test_six_wrong_codes_at_once_get_five_tries(client, capsys, db_session_factory):
    """STAGED: another session holds the record's row while six requests come
    in, and lets go once all six wait on it, so all six are inside the route
    before any has its answer. A count read before it is taken would let all
    six be compared."""
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    async with db_session_factory() as holder:
        await holder.execute(select(MagicLinkToken.id).where(MagicLinkToken.id == UUID(request_id)).with_for_update())
        tries = [asyncio.create_task(_try(client, request_id, _wrong(code, n))) for n in range(1, 7)]
        deadline, waiting = time.monotonic() + 60, 0
        async with db_session_factory() as watch:
            while waiting < 6 and time.monotonic() < deadline:
                # This database's own backends: another suite may be running
                # beside this one on the same server. Each look in a transaction
                # of its own: pg_stat_activity is read once a transaction, so a
                # connection opened after the first look would never be counted.
                waiting = await watch.scalar(
                    text(
                        "SELECT count(DISTINCT l.pid) FROM pg_locks l JOIN pg_stat_activity a ON a.pid = l.pid "
                        "WHERE NOT l.granted AND a.datname = current_database()"
                    )
                )
                await watch.rollback()
        await holder.rollback()
    answers = sorted(r.json()["detail"]["code"] for r in await asyncio.gather(*tries))
    assert waiting == 6, "the race was not staged — not every request waited on the row"
    assert answers == ["code_locked"] + ["wrong_code"] * 5
    assert (await _row(db_session_factory, request_id)).code_attempts == 5


async def test_the_try_is_committed_before_anything_is_compared(client, capsys, db_session_factory, monkeypatch):
    """The step that compares fails outright, and the try stands: it was
    committed before, so no refusal and no failure can give it back."""
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)

    def _breaks(*args, **kwargs):
        raise RuntimeError("the comparison's step failed")

    with monkeypatch.context() as broken:
        broken.setattr(code_limit.CodeLimit, "take", _breaks)
        with pytest.raises(RuntimeError):
            await _try(client, request_id, code)
    assert (await _row(db_session_factory, request_id)).code_attempts == 1
    await _is_signed_in_as(client, await _try(client, request_id, code), ACCOUNT)


async def test_an_invitation_revoked_before_the_code_makes_no_account_and_gives_no_try_back(
    client, capsys, db_session_factory
):
    headers, gathering_id = await _host_and_gathering(client, capsys)
    await _invite_to_gathering(client, capsys, headers, gathering_id, AUNT)
    request_id, code, _ = await _code_for(client, capsys, AUNT)
    async with db_session_factory() as db:
        await db.execute(
            update(GatheringInvitationPending)
            .where(GatheringInvitationPending.destination == AUNT)
            .values(revoked_at=_now(), expires_at=_now())
        )
        await db.commit()
    people = await _count(db_session_factory, Person)
    assert _refused(await _try(client, request_id, code), "code_expired")
    assert await _count(db_session_factory, Person) == people
    row = await _row(db_session_factory, request_id)
    # The consume rolled back with the refusal, as the link's does; the try didn't.
    assert (row.consumed_at, row.code_attempts) == (None, 1)


async def test_a_groups_link_turned_off_before_the_code_makes_no_account(client, capsys, db_session_factory):
    headers, group_id, token = await _group_with_link(client, capsys)
    request_id, code, _ = await _code_for(client, capsys, NAN, link_token=token)
    assert (await _revoke(client, headers, group_id)).status_code == 204
    assert _refused(await _try(client, request_id, code), "code_expired")
    assert await _count(db_session_factory, Person) == 1


# --- what is typed -----------------------------------------------------------------------


@pytest.mark.parametrize("shape", ["{0} {1}", "{0}-{1}", "  {0}{1}\n", "{0}\u00a0{1}", "{0} - {1}"])
async def test_spaces_and_hyphens_are_dropped(client, capsys, shape):
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    await _is_signed_in_as(client, await _try(client, request_id, shape.format(code[:3], code[3:])), ACCOUNT)


@pytest.mark.parametrize(
    "typed",
    [
        "",
        "   ",
        "12345",
        "1234567",
        "12345a",
        "123.456",
        "+12345",
        "\uff11\uff12\uff13\uff14\uff15\uff16",  # full-width digits
        "\u0661\u0662\u0663\u0664\u0665\u0666",  # Arabic-Indic digits
    ],
)
async def test_anything_but_six_ascii_digits_is_a_422_at_the_code_and_counts_as_no_try(
    client, capsys, db_session_factory, typed
):
    request_id, _, _ = await _code_for(client, capsys, ACCOUNT)
    response = await _try(client, request_id, typed)
    assert response.status_code == 422, response.text
    [entry] = response.json()["detail"]
    assert entry["loc"] == ["body", "code"]
    assert entry["msg"] == "Value error, The code is 6 digits."
    assert (await _row(db_session_factory, request_id)).code_attempts == 0
    assert code_limit.store.held(ACCOUNT) == 0


async def test_a_request_id_that_is_no_uuid_is_a_422_at_its_field(client):
    response = await _try(client, "not-an-id", "123456")
    assert response.status_code == 422
    assert [entry["loc"] for entry in response.json()["detail"]] == [["body", "request_id"]]
    assert "123456" not in response.text and "not-an-id" not in response.text


# --- one answer, whoever asked -----------------------------------------------------------


async def test_replaced_run_out_used_and_unknown_answer_alike_with_an_account_or_without(
    client, capsys, db_session_factory
):
    await _signed_in_headers(client, capsys, ACCOUNT)
    bodies = [(await _try(client, str(uuid4()), "123456")).content]

    async def spoiled(address: str, **values) -> str:
        """A record asked for, then left in the state named."""
        request_id = (await _ask(client, capsys, address))[0].json()["request_id"]
        if values:
            async with db_session_factory() as db:
                await db.execute(update(MagicLinkToken).where(MagicLinkToken.id == UUID(request_id)).values(**values))
                await db.commit()
        return request_id

    # Each address's own five requests in the window: one for the sign-in
    # above, and these four.
    for address in (ACCOUNT, STRANGER):
        records = [
            await spoiled(address),  # replaced by the next
            await spoiled(address, expires_at=_now() - timedelta(seconds=1)),  # run out
            await spoiled(address, consumed_at=_now()),  # used
            # Written before 0044, or by the old instance while it still serves.
            await spoiled(address, code_hash=None),
        ]
        for request_id in records:
            response = await _try(client, request_id, "123456")
            assert _refused(response, "code_expired"), response.text
            bodies.append(response.content)
            assert (await _row(db_session_factory, request_id)).code_attempts == 0
    assert len(bodies) == 9 and len(set(bodies)) == 1
    assert code_limit.store.held(ACCOUNT) == code_limit.store.held(STRANGER) == 0


async def test_wrong_and_locked_answer_alike_with_an_account_or_without(client, capsys, monkeypatch):
    # One code for both records, so no guess below can be right by chance.
    monkeypatch.setattr(auth_api.secrets, "randbelow", lambda n: 654321)
    await _signed_in_headers(client, capsys, ACCOUNT)
    answers = {}
    for address in (ACCOUNT, STRANGER):
        response, _ = await _ask(client, capsys, address)
        said = [await _try(client, response.json()["request_id"], "123456") for _ in range(6)]
        answers[address] = [(r.status_code, r.content, _same_headers(r)) for r in said]
    assert answers[ACCOUNT] == answers[STRANGER]
    codes = [json.loads(body)["detail"]["code"] for _, body, _ in answers[ACCOUNT]]
    assert codes == ["wrong_code"] * 5 + ["code_locked"]


# --- the day's limit ---------------------------------------------------------------------


async def _spend(client, capsys, address: str, wrong: int) -> None:
    """`wrong` wrong codes for the address, on a new email each five."""
    while wrong:
        request_id, code, _ = await _code_for(client, capsys, address)
        for n in range(min(wrong, 5)):
            assert _refused(await _try(client, request_id, _wrong(code, n + 1)), "wrong_code")
            wrong -= 1


async def test_ten_wrong_codes_in_a_day_lock_every_code_for_the_address_and_never_its_link(client, capsys):
    assert code_limit.WRONG_CODES_PER_DAY == 10
    await _spend(client, capsys, ACCOUNT, 10)
    request_id, code, link = await _code_for(client, capsys, ACCOUNT)
    right, wrong = await _try(client, request_id, code), await _try(client, request_id, _wrong(code))
    assert _refused(right, "code_locked")
    # The same answer, so a lock never says which was right.
    assert right.content == wrong.content
    assert code_limit.store.held(ACCOUNT) == 10
    # The address's link, and another address's code, as ever.
    assert TOKEN_REDIRECT_RE.match(await _verify(client, link))
    other, other_code, _ = await _code_for(client, capsys, SAM)
    await _is_signed_in_as(client, await _try(client, other, other_code), SAM)


async def test_the_days_limit_passes_with_the_day(client, capsys, clock):
    await _spend(client, capsys, ACCOUNT, 10)
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    clock.now += DAY - 1
    assert _refused(await _try(client, request_id, code), "code_locked")
    clock.now += 1
    await _is_signed_in_as(client, await _try(client, request_id, code), ACCOUNT)


async def test_an_address_nobody_holds_is_counted_the_same_way(client, capsys, monkeypatch):
    monkeypatch.setattr(auth_api.secrets, "randbelow", lambda n: 654321)
    for _ in range(2):
        response, _ = await _ask(client, capsys, STRANGER)
        for _ in range(5):
            assert _refused(await _try(client, response.json()["request_id"], "123456"), "wrong_code")
    assert code_limit.store.held(STRANGER) == 10
    response, _ = await _ask(client, capsys, STRANGER)
    assert _refused(await _try(client, response.json()["request_id"], "123456"), "code_locked")


def test_the_store_takes_a_right_code_free_and_refuses_the_eleventh_wrong_one():
    clock = Clock()
    store = code_limit.CodeLimit(clock)
    assert all(store.take(ACCOUNT, right=True) for _ in range(50))
    assert store.held(ACCOUNT) == 0
    assert [store.take(ACCOUNT, right=False) for _ in range(11)] == [True] * 10 + [False]
    assert store.held(ACCOUNT) == 10
    assert store.take(ACCOUNT, right=True) is False
    assert store.take(AUNT, right=True) is True
    # Each wrong one is forgotten a day after IT was tried.
    clock.now += DAY / 2
    assert store.take(AUNT, right=False) is True
    clock.now += DAY / 2
    assert (store.held(ACCOUNT), store.held(AUNT)) == (0, 1)
    assert store.take(ACCOUNT, right=True) is True


def test_the_store_holds_no_address_and_nothing_past_its_day():
    clock = Clock()
    store = code_limit.CodeLimit(clock)
    for n in range(500):
        store.take(f"person{n}@kinmail.net", right=False)
    assert store.addresses() == 500
    kept = repr(vars(store))
    assert "kinmail" not in kept and "person" not in kept
    # One more try, a day on, drops all five hundred: none is waited for.
    clock.now += DAY
    store.take(ACCOUNT, right=False)
    assert (len(store._tried), len(store._counts)) == (1, 1)


def test_the_store_checks_and_records_in_one_step_and_names_no_logger():
    source = re.sub(r'"""[\s\S]*?"""|#.*', "", inspect.getsource(code_limit))
    assert "def take" in source
    for word in ("await", "async", "logging", "getLogger", "print("):
        assert word not in source, word


# --- nowhere but the email ---------------------------------------------------------------


async def test_no_code_is_in_any_log_record_or_line_in_provider_mode(
    client, capsys, caplog, db_session_factory, provider, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(auth_api.secrets, "randbelow", lambda n: 90417)
    await _plant_invitation(db_session_factory, AUNT)
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    response, printed = await _ask(client, capsys, AUNT)
    request_id = response.json()["request_id"]
    assert CODE_RE.search(_payload(provider.requests[0])["text"]).group(1) == "090417"
    answers = [
        await _try(client, request_id, "090418"),
        await _try(client, request_id, "090417x"),
        await _try(client, request_id, "090 417"),
        await _try(client, request_id, "090417"),
    ]
    assert [r.status_code for r in answers] == [409, 422, 200, 409]
    printed += capsys.readouterr().out
    assert caplog.records, "nothing was captured, so this would prove nothing"
    for typed in ("090417", "090418", "090 417"):
        assert typed not in caplog.text and typed not in printed
        for record in caplog.records:
            assert typed not in record.getMessage() and typed not in str(record.args)
        for answer in answers:
            assert typed not in answer.text
    assert AUNT not in printed


# --- migration 0044 and the verifier -----------------------------------------------------

# 521 at head 0043 (CK-114); four shape lines and three data lines.
NEW_LINES = 7

SHAPE = {
    "hash": "magic_link_tokens.code_hash is nullable",
    "hash_type": "magic_link_tokens.code_hash is text with no server default",
    "attempts": "magic_link_tokens.code_attempts is NOT NULL",
    "attempts_type": "magic_link_tokens.code_attempts is an integer with server default 0",
}
KEYED_LABEL = "every sign-in code is stored as a 64-character hash, never as a code"
TRIES_LABEL = "no sign-in record holds fewer than 0 or more than 5 tries at its code"
CODELESS_LABEL = "no tries are counted on a sign-in record that has no code"


def test_the_verifier_counts_seven_lines_more():
    assert len(SHAPE) + 3 == NEW_LINES
    # Since: CK-116's seven on past messages (tests/test_chat_history.py), 535,
    # and CK-117's ten on the timeline (tests/test_chat_timeline.py), 545.
    assert VERIFIER_TOTAL == 521 + NEW_LINES + 7 + 10 + 47 + 7 == 599


def _tally(red: tuple[str, ...] = ()) -> str:
    passed, failed, code, out = _verifier()
    assert (passed, failed, code) == (VERIFIER_TOTAL - len(red), len(red), 1 if red else 0), out
    for label in red:
        assert f"FAIL  {label}" in out, (label, out)
    return out


async def _columns(db_session_factory) -> list[str]:
    async with db_session_factory() as db:
        return list(
            await db.scalars(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'magic_link_tokens' "
                    "AND column_name LIKE 'code%' ORDER BY column_name"
                )
            )
        )


async def test_0044_round_trip_and_a_row_that_names_neither_column(
    client, capsys, db_session_factory, at_head_afterwards  # noqa: F811
):
    # The old instance's INSERT, which goes on during the pre-deploy.
    old = (
        "INSERT INTO magic_link_tokens (id, email, token_hash, expires_at, tos_version) "
        "VALUES (:i, 'old@example.com', :h, now() + interval '15 minutes', 8)"
    )
    first, second, raw = uuid4(), uuid4(), "a-link-from-before"
    assert await _columns(db_session_factory) == ["code_attempts", "code_hash"]
    async with db_session_factory() as db:
        await db.execute(text(old), {"i": first, "h": hash_token("another")})
        await db.commit()
    row = await _row(db_session_factory, str(first))
    assert (row.code_hash, row.code_attempts) == (None, 0)
    assert _refused(await _try(client, str(first), "123456"), "code_expired")

    lines = await _migrate("downgrade", "0043", capsys)
    assert any(m.startswith("Running downgrade 0044 -> 0043") for m in lines), lines
    assert await _columns(db_session_factory) == []
    async with db_session_factory() as db:
        await db.execute(text(old), {"i": second, "h": hash_token(raw)})
        await db.commit()
    lines = await _migrate("upgrade", "head", capsys)
    assert any(m.startswith("Running upgrade 0043 -> 0044") for m in lines), lines
    assert await _columns(db_session_factory) == ["code_attempts", "code_hash"]
    # Nothing backfilled: a record from before has no code, and its link works.
    row = await _row(db_session_factory, str(second))
    assert (row.code_hash, row.code_attempts) == (None, 0)
    assert TOKEN_REDIRECT_RE.match(await _verify(client, f"/auth/verify?token={raw}"))


async def test_the_verifiers_lines_pass_and_fail_on_each_plant(client, capsys, db_session_factory):
    request_id, code, _ = await _code_for(client, capsys, ACCOUNT)
    await _try(client, request_id, _wrong(code))
    out = _tally()
    for label in (*SHAPE.values(), KEYED_LABEL, TRIES_LABEL, CODELESS_LABEL):
        assert f"PASS  {label}" in out, (label, out)
    p = {"r": UUID(request_id), "h": (await _row(db_session_factory, request_id)).code_hash, "c": code}
    alter = "ALTER TABLE magic_link_tokens ALTER COLUMN "
    record = "UPDATE magic_link_tokens SET {} WHERE id = :r"
    plants = (
        (f"{alter}code_hash SET NOT NULL", f"{alter}code_hash DROP NOT NULL", SHAPE["hash"]),
        (f"{alter}code_hash SET DEFAULT ''", f"{alter}code_hash DROP DEFAULT", SHAPE["hash_type"]),
        (f"{alter}code_attempts DROP NOT NULL", f"{alter}code_attempts SET NOT NULL", SHAPE["attempts"]),
        (f"{alter}code_attempts DROP DEFAULT", f"{alter}code_attempts SET DEFAULT 0", SHAPE["attempts_type"]),
        (record.format("code_hash = :c"), record.format("code_hash = :h"), KEYED_LABEL),
        (record.format("code_attempts = 6"), record.format("code_attempts = 1"), TRIES_LABEL),
        (record.format("code_attempts = -1"), record.format("code_attempts = 1"), TRIES_LABEL),
        (record.format("code_hash = NULL"), record.format("code_hash = :h"), CODELESS_LABEL),
    )
    for plant, undo, red in plants:
        async with _planted_many(db_session_factory, plant, undo, p):
            _tally((red,))
    _tally()

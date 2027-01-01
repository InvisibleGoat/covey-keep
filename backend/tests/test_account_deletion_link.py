"""Deleting an account takes a link from its email (CK-109; the launch
inventory's row 4, re-verification before deletion; the content-removal
record §5.1 item 2).

Settings asks — `POST /me/account-deletion`, a live session, no field — and
a link goes to the account's OWN address, its token in the URL FRAGMENT of a
frontend page (`/account-deletion#token=…`), never a query: mail services and
scanners fetch the links in a message, and a fragment rides no request. The
page reads the link (`POST /auth/account-deletion/preview`) and deletes only
when the person presses Delete my account (`POST /auth/account-deletion/
confirm`), both unauthenticated, the token in the body. The confirm is the
old route's contract, unchanged: Stripe first, then one transaction — the
guarded consume, the anonymization and every leg, and the person's other
deletion links — so the consumed row stays until the reaper takes it, and a
second opening reads `used`. `POST /me/delete` is gone.

`account_deletion_requests` holds a person's id, a token's hash and three
times: no address, no IP, no session (migration 0041; database-schema
decision 57). The verifier gains its shape and two data lines: a link is
spent exactly when its person is deleted."""

import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, update

from app.api import profile as profile_router
from app.models import AccountDeletionRequest, Person, Session
from app.security import hash_token
from app.services.retention import EPHEMERAL_TABLES, PURGE_GRACE
from tests.test_account_deletion import (
    ASK,
    CONFIRM,
    PREVIEW,
    _signed_in_headers,
    confirm_deletion,
    delete_account,
    deletion_token,
)
from tests.test_auth import _sign_in
from tests.test_chat_schema import _assert_green, _assert_red, _planted_many
from tests.test_email_change import _capture_change_link, _console_sends, _verify
from tests.test_group_membership import VERIFIER_TOTAL
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture

# THE WORDS (Steven, 2026-12-04, Q3): the email.
SUBJECT = "Delete your CoveyKeep account?"
BODY = (
    "Someone signed in to your CoveyKeep account asked to delete it.\n\n"
    "If that was you, open this link. Your account is deleted only when you confirm on the page it opens:\n"
    "{link}\n\n"
    "Deleting your account removes your email address and your name. Your photos, messages and answers "
    'stay in their groups and gatherings, under "a former member". This cannot be undone.\n\n'
    "The link works for 1 hour and can be used once. If you didn't ask for this, ignore this email and "
    "nothing will be deleted."
)
LINK = re.compile(r"http://localhost:5173/account-deletion#token=([A-Za-z0-9_\-]{43})")

WAITING_LABEL = "no deletion link waits for a deleted account"
SPENT_LABEL = "no deletion link is spent for a live account"



def test_the_verifier_counts_six_lines_more():
    # 502 at head 0040 (CK-108); CK-109's four shape lines and two data lines
    # made 508; CK-111's eight (tests/test_first_account.py) make 516,
    # CK-114's five on the photo backup (tests/test_backup.py) 521, and
    # CK-115's seven on the sign-in code (tests/test_sign_in_codes.py) 528, and
    # CK-116's seven on past messages (tests/test_chat_history.py) 535, and
    # CK-117's ten on the timeline (tests/test_chat_timeline.py) 545.
    assert VERIFIER_TOTAL == 502 + 6 + 8 + 5 + 7 + 7 + 10 + 47 + 7 == 599


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _person(db_session_factory, address: str) -> Person:
    async with db_session_factory() as db:
        return (await db.execute(select(Person).where(Person.email == address))).scalar_one()


async def _requests(db_session_factory, person_id) -> list[AccountDeletionRequest]:
    async with db_session_factory() as db:
        return list(
            (
                await db.execute(
                    select(AccountDeletionRequest)
                    .where(AccountDeletionRequest.person_id == person_id)
                    .order_by(AccountDeletionRequest.created_at)
                )
            ).scalars()
        )


async def _preview(client, token: str) -> dict:
    response = await client.post(PREVIEW, json={"token": token})
    assert response.status_code == 200, response.text
    return response.json()


def _refused(response, code: str) -> None:
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == code, response.text


async def _still_whole(client, db_session_factory, headers, address: str) -> None:
    person = await _person(db_session_factory, address)
    assert person.anonymized_at is None
    assert (await client.get("/me/profile", headers=headers)).status_code == 200


# --- asking --------------------------------------------------------------------------------


async def test_asking_needs_a_session(client):
    assert (await client.post(ASK)).status_code == 401


async def test_asking_sends_one_email_to_the_accounts_own_address_with_the_token_in_a_fragment(
    client, capsys, db_session_factory
):
    address = "asker@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    capsys.readouterr()
    response = await client.post(ASK, headers=headers)
    assert response.status_code == 202, response.text
    out = capsys.readouterr().out
    sends = _console_sends(out)
    # One message, to the account's own address, and to no one else.
    assert list(sends) == [address], out
    message = sends[address]
    match = LINK.search(message)
    assert match, message
    raw = match.group(1)
    assert message.startswith(f"{address} subject={SUBJECT!r}\n"), message
    assert BODY.format(link=match.group(0)) in message, message
    # The token is in the fragment and nowhere in a query; the answer names it nowhere.
    assert "?token=" not in message
    assert raw not in response.text
    # Hashed at rest, and the row holds nothing but its six columns.
    (row,) = await _requests(db_session_factory, (await _person(db_session_factory, address)).id)
    assert row.token_hash == hash_token(raw) and raw not in row.token_hash
    assert row.consumed_at is None
    assert timedelta(minutes=59) < row.expires_at - row.created_at <= timedelta(hours=1, seconds=5)
    async with db_session_factory() as db:
        names = set(
            (
                await db.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'account_deletion_requests'"
                    )
                )
            ).scalars()
        )
    assert names == {"id", "person_id", "token_hash", "expires_at", "consumed_at", "created_at"}
    # Asking deletes nothing: the account works as it did.
    await _still_whole(client, db_session_factory, headers, address)


async def test_asking_takes_no_field(client, capsys, db_session_factory):
    address = "nofield@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    assert (await client.post(ASK, json={}, headers=headers)).status_code == 202
    for body in ({"confirm": "DELETE"}, {"email": address}):
        assert (await client.post(ASK, json=body, headers=headers)).status_code == 422, body
    await _still_whole(client, db_session_factory, headers, address)


async def test_asking_again_expires_the_earlier_link_so_only_the_newest_works(client, capsys, db_session_factory):
    address = "twice@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    first = await deletion_token(client, headers)
    second = await deletion_token(client, headers)
    assert await _preview(client, first) == {"status": "expired"}
    assert await _preview(client, second) == {"status": "ready", "email": address}
    _refused(await confirm_deletion(client, first), "expired")
    await _still_whole(client, db_session_factory, headers, address)
    assert (await confirm_deletion(client, second)).status_code == 204


async def test_asking_is_limited_per_person(client, capsys, db_session_factory):
    address = "eager@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    for _ in range(5):
        assert (await client.post(ASK, headers=headers)).status_code == 202
    capsys.readouterr()
    assert (await client.post(ASK, headers=headers)).status_code == 429
    assert _console_sends(capsys.readouterr().out) == {}
    person = await _person(db_session_factory, address)
    assert len(await _requests(db_session_factory, person.id)) == 5


async def test_asking_reaps_links_past_their_grace(client, capsys, db_session_factory):
    assert "account_deletion_requests" in EPHEMERAL_TABLES
    address = "reaped@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    person = await _person(db_session_factory, address)
    stale = _now() - PURGE_GRACE - timedelta(minutes=1)
    async with db_session_factory() as db:
        db.add(
            AccountDeletionRequest(
                person_id=person.id, token_hash=hash_token("old-" + uuid4().hex), expires_at=stale
            )
        )
        await db.commit()
    assert len(await _requests(db_session_factory, person.id)) == 1
    await client.post(ASK, headers=headers)
    (row,) = await _requests(db_session_factory, person.id)
    assert row.expires_at > _now()


# --- the page reads the link ---------------------------------------------------------------


async def test_the_preview_answers_its_four_statuses_and_names_the_address_only_when_ready(
    client, capsys, db_session_factory
):
    address = "previewed@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    token = await deletion_token(client, headers)
    assert await _preview(client, token) == {"status": "ready", "email": address}
    assert await _preview(client, "not-a-real-token") == {"status": "invalid"}
    assert await _preview(client, "") == {"status": "invalid"}
    # Reading the link deletes nothing, however often.
    assert await _preview(client, token) == {"status": "ready", "email": address}
    await _still_whole(client, db_session_factory, headers, address)
    async with db_session_factory() as db:
        await db.execute(update(AccountDeletionRequest).values(expires_at=_now() - timedelta(seconds=1)))
        await db.commit()
    assert await _preview(client, token) == {"status": "expired"}
    fresh = await deletion_token(client, headers)
    assert (await confirm_deletion(client, fresh)).status_code == 204
    assert await _preview(client, fresh) == {"status": "used"}


async def test_the_token_rides_the_body_never_the_address(client, capsys, db_session_factory):
    address = "bodyonly@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    token = await deletion_token(client, headers)
    for path in (PREVIEW, CONFIRM):
        assert (await client.get(path, params={"token": token})).status_code == 405, path
        assert (await client.post(path, params={"token": token})).status_code == 422, path
        assert (await client.post(path, json={"token": token, "extra": 1})).status_code == 422, path
    await _still_whole(client, db_session_factory, headers, address)


# --- the page deletes ----------------------------------------------------------------------


async def test_confirming_deletes_the_account_and_a_second_opening_reads_used(client, capsys, db_session_factory):
    address = "confirmer@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    await _sign_in(client, capsys, address)  # a second device
    person_id = (await _person(db_session_factory, address)).id
    token = await deletion_token(client, headers)
    response = await confirm_deletion(client, token)
    assert response.status_code == 204, response.text
    assert response.content == b""
    async with db_session_factory() as db:
        person = await db.get(Person, person_id)
        assert person.email is None and person.anonymized_at is not None
        assert await db.scalar(select(func.count()).select_from(Session)) == 0
    assert (await client.get("/me/profile", headers=headers)).status_code == 401
    # The consumed row stays, naming the anonymized person and nothing else.
    (row,) = await _requests(db_session_factory, person_id)
    assert row.consumed_at is not None
    assert await _preview(client, token) == {"status": "used"}
    _refused(await confirm_deletion(client, token), "used")


async def test_confirming_deletes_the_persons_other_links_and_keeps_the_consumed_one(
    client, capsys, db_session_factory
):
    address = "manylinks@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    person_id = (await _person(db_session_factory, address)).id
    await deletion_token(client, headers)
    await deletion_token(client, headers)
    token = await deletion_token(client, headers)
    # The two earlier links are expired, waiting for the reaper.
    assert len(await _requests(db_session_factory, person_id)) == 3
    assert (await confirm_deletion(client, token)).status_code == 204
    (row,) = await _requests(db_session_factory, person_id)
    assert row.token_hash == hash_token(token) and row.consumed_at is not None


async def test_an_expired_or_invalid_link_refuses_and_deletes_nothing(client, capsys, db_session_factory):
    address = "toolate@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    token = await deletion_token(client, headers)
    _refused(await confirm_deletion(client, "no-such-token"), "invalid")
    async with db_session_factory() as db:
        await db.execute(update(AccountDeletionRequest).values(expires_at=_now() - timedelta(seconds=1)))
        await db.commit()
    _refused(await confirm_deletion(client, token), "expired")
    await _still_whole(client, db_session_factory, headers, address)
    (row,) = await _requests(db_session_factory, (await _person(db_session_factory, address)).id)
    assert row.consumed_at is None


async def test_a_link_for_an_account_already_deleted_another_way_is_invalid(client, capsys, db_session_factory):
    """Belt and braces: the deletion deletes every waiting link in its
    transaction, so a waiting link for an anonymized person is a state no
    route leaves — read as invalid, never as ready, and never deleting."""
    address = "elsewhere@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    token = await deletion_token(client, headers)
    async with db_session_factory() as db:
        await db.execute(update(Person).where(Person.email == address).values(anonymized_at=_now()))
        await db.commit()
    assert await _preview(client, token) == {"status": "invalid"}
    _refused(await confirm_deletion(client, token), "invalid")


async def test_an_email_change_voids_a_waiting_deletion_link(client, capsys, db_session_factory):
    address = "changing@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    token = await deletion_token(client, headers)
    link = await _capture_change_link(client, capsys, headers, "changed@example.com")
    assert (await _verify(client, link)).endswith("#status=success")
    assert await _preview(client, token) == {"status": "expired"}
    _refused(await confirm_deletion(client, token), "expired")
    await _still_whole(client, db_session_factory, headers, "changed@example.com")


async def test_post_me_delete_is_gone(client, capsys, db_session_factory):
    address = "stalebundle@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    response = await client.post("/me/delete", json={"confirm": "DELETE"}, headers=headers)
    assert response.status_code == 404, response.text
    await _still_whole(client, db_session_factory, headers, address)


async def test_no_record_carries_the_token_or_the_address(client, capsys, caplog, db_session_factory):
    caplog.set_level(logging.DEBUG)
    address = "quiet@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    caplog.clear()
    token = await deletion_token(client, headers)
    await _preview(client, token)
    assert (await confirm_deletion(client, token)).status_code == 204
    _refused(await confirm_deletion(client, token), "used")
    for record in caplog.records:
        written = record.getMessage()
        assert token not in written, record.name
        if not record.name.startswith("httpx"):
            assert address not in written, record.name


# --- migration 0041 and the verifier -------------------------------------------------------


async def test_0041_makes_the_table_and_its_downgrade_drops_it(db_session_factory, capsys, at_head_afterwards):
    async def present() -> bool:
        async with db_session_factory() as db:
            return bool(
                await db.scalar(text("SELECT count(*) FROM pg_tables WHERE tablename = 'account_deletion_requests'"))
            )

    assert await present()
    lines = await _migrate("downgrade", "0040", capsys)
    assert any(m.startswith("Running downgrade 0041 -> 0040") for m in lines), lines
    assert not await present()
    lines = await _migrate("upgrade", "head", capsys)
    assert any(m.startswith("Running upgrade 0040 -> 0041") for m in lines), lines
    assert await present()


async def test_the_verifiers_deletion_lines_pass_and_fail_on_each_plant(client, capsys, db_session_factory):
    live_address, gone_address = "staying@example.com", "going@example.com"
    await _signed_in_headers(client, capsys, live_address)
    assert (await delete_account(client, await _signed_in_headers(client, capsys, gone_address))).status_code == 204
    live = await _person(db_session_factory, live_address)
    async with db_session_factory() as db:
        gone_id = (
            await db.execute(select(AccountDeletionRequest.person_id).where(AccountDeletionRequest.consumed_at.is_not(None)))
        ).scalar_one()
    out = _assert_green()
    for label in (WAITING_LABEL, SPENT_LABEL):
        assert f"PASS  {label}" in out, out
    p = {"live": live.id, "gone": gone_id, "a": uuid4(), "b": uuid4()}
    for plant, undo, label in (
        (
            "INSERT INTO account_deletion_requests (id, person_id, token_hash, expires_at) "
            "VALUES (:a, :gone, 'planted-waiting', now() + interval '1 hour')",
            "DELETE FROM account_deletion_requests WHERE id = :a",
            WAITING_LABEL,
        ),
        (
            # Expired and never consumed counts too: the deletion deletes every
            # link but the one it consumed, run out or not.
            "INSERT INTO account_deletion_requests (id, person_id, token_hash, expires_at) "
            "VALUES (:a, :gone, 'planted-run-out', now() - interval '1 minute')",
            "DELETE FROM account_deletion_requests WHERE id = :a",
            WAITING_LABEL,
        ),
        (
            "INSERT INTO account_deletion_requests (id, person_id, token_hash, expires_at, consumed_at) "
            "VALUES (:b, :live, 'planted-spent', now() + interval '1 hour', now())",
            "DELETE FROM account_deletion_requests WHERE id = :b",
            SPENT_LABEL,
        ),
    ):
        async with _planted_many(db_session_factory, plant, undo, p):
            _assert_red([label])
    _assert_green()
    assert isinstance(live.id, UUID)

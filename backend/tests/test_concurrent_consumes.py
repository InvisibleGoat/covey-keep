"""The five single-use consumes and the two revokes, each with a second
request arriving at once (CK-107).

Each race is STAGED, never timed (`tests/test_race_backstops.py`'s rules):
the competitor commits from a SECOND session at one moment of the route's
own transaction, after its read of the row and before its write, keyed on
the route's own statement, and every test asserts its staging fired so
none passes vacuously. Until CK-107 each of these read the row, then
ASSIGNED its stamp on the loaded object: two at once both read it live,
and the second either redeemed it again (two sessions from one passkey
challenge) or met a CHECK or a UNIQUE at its flush — a 500 whose log line
printed the invitee's address. Each now consumes or revokes by a guarded
UPDATE whose rowcount decides, and the second request gets the answer the
same request gets one second later."""

import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    EmailChangeRequest,
    GatheringInvitation,
    GatheringInvitationPending,
    GroupInvitationPending,
    Membership,
    Person,
    Session,
    WebauthnChallenge,
    WebauthnCredential,
)
from tests.test_email_change import RESULT, _capture_change_link, _verify
from tests.test_gatherings import _create, _signed_in_headers
from tests.test_group_invitations import _invite_token as _group_invite_token
from tests.test_group_membership import _cast, _person_id
from tests.test_invitations import _invite_token
from tests.test_passkeys import SoftPasskey, _enrol
from tests.test_race_backstops import STAGE_BOUND, _select_from, _stage

import asyncio


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stage_get(monkeypatch, *, entity, competitor) -> dict:
    """`_stage` for a route whose read of the row is `db.get(entity, id)`:
    `AsyncSession.get` goes through neither `execute` nor `scalar`, so it is
    wrapped on its own. The competitor runs once, AFTER the route's get of
    `entity` has returned, bounded as `_stage`'s is."""
    state = {"fired": False}
    real_get = AsyncSession.get

    async def wrapped(self, model, ident, *args, **kwargs):
        result = await real_get(self, model, ident, *args, **kwargs)
        if not state["fired"] and model is entity:
            state["fired"] = True
            await asyncio.wait_for(competitor(), timeout=STAGE_BOUND)
        return result

    monkeypatch.setattr(AsyncSession, "get", wrapped)
    return state


def _no_record_holds(caplog, *values: str) -> None:
    for record in caplog.records:
        written = record.getMessage() + (logging.Formatter().formatException(record.exc_info) if record.exc_info else "")
        for value in values:
            assert value not in written, f"a log record holds {value!r}: {record.name}"


async def _pending_gathering_row(db_session_factory) -> GatheringInvitationPending:
    async with db_session_factory() as db:
        return (await db.execute(select(GatheringInvitationPending))).scalar_one()


async def _pending_group_row(db_session_factory) -> GroupInvitationPending:
    async with db_session_factory() as db:
        return (await db.execute(select(GroupInvitationPending))).scalar_one()


# --- a passkey's setup, finished twice -----------------------------------------------


async def test_one_passkey_setup_finished_twice_at_once_answers_the_second_no_setup_in_progress(
    client, capsys, db_session_factory, monkeypatch
):
    """The first completion consumes the challenge and stores the
    credential (staged from a second session, after the second
    completion's read of the challenge). The second must answer the 400 a
    spent challenge answers — never verify against it, and never a second
    credential or a 409 from the credential check."""
    headers = await _signed_in_headers(client, capsys, "owner@example.com")
    passkey = SoftPasskey()
    begin = await client.post("/me/passkeys/register/begin", headers=headers)
    credential = passkey.register(begin.json())
    person_id = await _person_id(db_session_factory, "owner@example.com")

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(
                update(WebauthnChallenge)
                .where(WebauthnChallenge.person_id == person_id)
                .values(consumed_at=_now())
            )
            db.add(
                WebauthnCredential(
                    person_id=person_id,
                    credential_id=credential["id"],
                    public_key=b"stand-in",
                    sign_count=0,
                    backup_eligible=False,
                )
            )
            await db.commit()

    staged = _stage(monkeypatch, when=_select_from("webauthn_challenges"), competitor=competitor)
    response = await client.post(
        "/me/passkeys/register/complete", json={"credential": credential}, headers=headers
    )
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "No passkey setup in progress — start again."
    async with db_session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(WebauthnCredential)) == 1


# --- a passkey's sign-in, finished twice ---------------------------------------------


async def test_one_passkey_challenge_signed_twice_at_once_makes_one_session(
    client, capsys, db_session_factory, monkeypatch
):
    """Two completions of one sign-in challenge: the first consumes it
    (staged after the second's read of the challenge). The second must
    answer the sign-in failure a spent challenge answers, and mint no
    session — until CK-107 it assigned the stamp over the first's and
    signed in again."""
    headers = await _signed_in_headers(client, capsys, "owner@example.com")
    passkey = SoftPasskey()
    await _enrol(client, headers, passkey)
    begin = await client.post("/auth/passkey/begin")
    assertion = passkey.sign(begin.json())
    async with db_session_factory() as db:
        sessions_before = await db.scalar(select(func.count()).select_from(Session))

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(
                update(WebauthnChallenge)
                .where(WebauthnChallenge.purpose == "authenticate")
                .values(consumed_at=_now())
            )
            await db.commit()

    staged = _stage(monkeypatch, when=_select_from("webauthn_challenges"), competitor=competitor)
    response = await client.post("/auth/passkey/complete", json={"credential": assertion})
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Passkey sign-in failed."
    async with db_session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(Session)) == sessions_before


# --- an email change's link, opened twice --------------------------------------------


async def test_one_email_change_link_opened_twice_at_once_answers_the_second_used(
    client, capsys, db_session_factory, monkeypatch
):
    """The first opening completes the change (staged after the second's
    read of the request row): the address moves and the request is
    consumed. The second must answer `used`, as the same link opened a
    second later does — until CK-107 its holder check found the person the
    first had just moved and answered `taken`."""
    headers = await _signed_in_headers(client, capsys, "before@example.com")
    link = await _capture_change_link(client, capsys, headers, "after@example.com")
    person_id = await _person_id(db_session_factory, "before@example.com")

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(update(Person).where(Person.id == person_id).values(email="after@example.com"))
            await db.execute(update(EmailChangeRequest).values(consumed_at=_now()))
            await db.commit()

    staged = _stage(monkeypatch, when=_select_from("email_change_requests"), competitor=competitor)
    location = await _verify(client, link)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert location == RESULT + "used"


async def test_an_email_change_whose_address_is_taken_meanwhile_answers_taken_and_keeps_the_link(
    client, capsys, db_session_factory, monkeypatch, caplog
):
    """Someone else takes the new address after the route's own holder
    check has found it free (staged after that check). The route's write
    meets `people.email`'s UNIQUE at the next statement's autoflush, which
    until CK-107 escaped as a 500 whose record printed the address. Now it
    rolls back and answers `taken`, the link left unconsumed — the proof of
    inbox control stands — and no record holds the address."""
    caplog.set_level(logging.DEBUG)
    headers = await _signed_in_headers(client, capsys, "mover@example.com")
    link = await _capture_change_link(client, capsys, headers, "contested@example.com")
    other_id = await _person_id(db_session_factory, await _sign_up(client, capsys, "other@example.com"))

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(update(Person).where(Person.id == other_id).values(email="contested@example.com"))
            await db.commit()

    staged = _stage(
        monkeypatch,
        when=_select_from("people", containing="people.email ="),
        competitor=competitor,
    )
    caplog.clear()
    location = await _verify(client, link)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert location == RESULT + "taken"
    async with db_session_factory() as db:
        assert (await db.execute(select(EmailChangeRequest.consumed_at))).scalars().all() == [None]
        emails = set((await db.execute(select(Person.email))).scalars().all())
    assert emails == {"mover@example.com", "contested@example.com"}
    _no_record_holds(caplog, "contested@example.com")


async def _sign_up(client, capsys, address: str) -> str:
    await _signed_in_headers(client, capsys, address)
    return address


# --- an invitation accepted while its sender revokes it ------------------------------


async def test_a_gathering_invitation_revoked_while_it_is_accepted_answers_revoked(
    client, capsys, db_session_factory, monkeypatch, caplog
):
    """The host revokes (staged after the acceptance's read of the token's
    row). Until CK-107 the acceptance assigned `consumed_at` on its loaded
    row, and the next statement's autoflush met `consumed_or_revoked` — a
    500 printing the address and the token's hash. Now its guarded consume
    takes nothing, and it answers the token's own status."""
    caplog.set_level(logging.DEBUG)
    host = await _signed_in_headers(client, capsys, "host@example.com")
    gathering_id = (await _create(client, host))["id"]
    token = await _invite_token(client, capsys, host, gathering_id, "guest@example.com")
    guest = await _signed_in_headers(client, capsys, "guest@example.com")

    async def competitor() -> None:
        async with db_session_factory() as db:
            now = _now()
            await db.execute(update(GatheringInvitationPending).values(revoked_at=now, expires_at=now))
            await db.commit()

    staged = _stage(
        monkeypatch,
        when=_select_from("gathering_invitations_pending", containing="token_hash"),
        competitor=competitor,
    )
    caplog.clear()
    response = await client.post("/invitations/accept", json={"token": token}, headers=guest)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "revoked", "gathering_id": None}
    row = await _pending_gathering_row(db_session_factory)
    assert row.consumed_at is None and row.revoked_at is not None
    async with db_session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(GatheringInvitation)) == 0
    _no_record_holds(caplog, "guest@example.com")


async def test_a_group_invitation_revoked_while_it_is_accepted_answers_revoked(
    client, capsys, db_session_factory, monkeypatch, caplog
):
    """The same race on a group's invitation: no membership, the revoke
    standing, and no 500 printing the address."""
    caplog.set_level(logging.DEBUG)
    cast = await _cast(client, capsys, db_session_factory)
    token = await _group_invite_token(client, capsys, cast.admin, cast.group_id, "newcomer@example.com")
    newcomer = await _signed_in_headers(client, capsys, "newcomer@example.com")
    newcomer_person = await _person_id(db_session_factory, "newcomer@example.com")

    async def competitor() -> None:
        async with db_session_factory() as db:
            now = _now()
            await db.execute(update(GroupInvitationPending).values(revoked_at=now, expires_at=now))
            await db.commit()

    staged = _stage(
        monkeypatch,
        when=_select_from("group_invitations_pending", containing="token_hash"),
        competitor=competitor,
    )
    caplog.clear()
    response = await client.post("/group-invitations/accept", json={"token": token}, headers=newcomer)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "revoked", "group_id": None}
    row = await _pending_group_row(db_session_factory)
    assert row.consumed_at is None and row.revoked_at is not None
    async with db_session_factory() as db:
        held = await db.scalar(
            select(func.count()).select_from(Membership).where(Membership.person_id == newcomer_person)
        )
    assert held == 0
    _no_record_holds(caplog, "newcomer@example.com")


# --- an invitation revoked while it is accepted --------------------------------------


async def test_a_gathering_invitation_accepted_while_it_is_revoked_answers_the_404(
    client, capsys, db_session_factory, monkeypatch, caplog
):
    """The guest accepts (staged after the revoke's read of the row). Until
    CK-107 the revoke assigned `revoked_at` on its loaded row and met
    `consumed_or_revoked` at its commit — a 500 printing the address. Now
    its guarded UPDATE takes nothing and it answers the 404 an accepted
    invitation gets; the acceptance stands."""
    caplog.set_level(logging.DEBUG)
    host = await _signed_in_headers(client, capsys, "host@example.com")
    gathering_id = (await _create(client, host))["id"]
    await _invite_token(client, capsys, host, gathering_id, "guest@example.com")
    pending = await _pending_gathering_row(db_session_factory)

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(update(GatheringInvitationPending).values(consumed_at=_now()))
            await db.commit()

    staged = _stage_get(monkeypatch, entity=GatheringInvitationPending, competitor=competitor)
    caplog.clear()
    response = await client.delete(f"/invitations/pending/{pending.id}", headers=host)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 404, response.text
    row = await _pending_gathering_row(db_session_factory)
    assert row.consumed_at is not None and row.revoked_at is None
    _no_record_holds(caplog, "guest@example.com")


async def test_a_gathering_invitation_revoked_twice_at_once_answers_both_204(
    client, capsys, db_session_factory, monkeypatch
):
    """The second revoke answered the idempotent 204 before CK-107 too, but
    assigned its own instant over the first's (red on `ee44663`: the stamp
    read back was the second's). The guarded revoke keeps the 204 and the
    first revoke's instant."""
    host = await _signed_in_headers(client, capsys, "host@example.com")
    gathering_id = (await _create(client, host))["id"]
    await _invite_token(client, capsys, host, gathering_id, "guest@example.com")
    pending = await _pending_gathering_row(db_session_factory)
    first = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(update(GatheringInvitationPending).values(revoked_at=first, expires_at=first))
            await db.commit()

    staged = _stage_get(monkeypatch, entity=GatheringInvitationPending, competitor=competitor)
    response = await client.delete(f"/invitations/pending/{pending.id}", headers=host)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 204, response.text
    assert (await _pending_gathering_row(db_session_factory)).revoked_at == first


async def test_a_group_invitation_accepted_while_it_is_revoked_answers_the_404(
    client, capsys, db_session_factory, monkeypatch, caplog
):
    """The same race on a group's invitation."""
    caplog.set_level(logging.DEBUG)
    cast = await _cast(client, capsys, db_session_factory)
    await _group_invite_token(client, capsys, cast.admin, cast.group_id, "newcomer@example.com")
    pending = await _pending_group_row(db_session_factory)

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(update(GroupInvitationPending).values(consumed_at=_now()))
            await db.commit()

    staged = _stage_get(monkeypatch, entity=GroupInvitationPending, competitor=competitor)
    caplog.clear()
    response = await client.delete(
        f"/groups/{cast.group_id}/invitations/{pending.id}", headers=cast.admin
    )
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 404, response.text
    row = await _pending_group_row(db_session_factory)
    assert row.consumed_at is not None and row.revoked_at is None
    _no_record_holds(caplog, "newcomer@example.com")


async def test_a_group_invitation_revoked_twice_at_once_answers_both_204(
    client, capsys, db_session_factory, monkeypatch
):
    """As the gathering's: the idempotent 204, and the first revoke's
    instant, which the second overwrote before CK-107."""
    cast = await _cast(client, capsys, db_session_factory)
    await _group_invite_token(client, capsys, cast.admin, cast.group_id, "newcomer@example.com")
    pending = await _pending_group_row(db_session_factory)
    first = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    async def competitor() -> None:
        async with db_session_factory() as db:
            await db.execute(update(GroupInvitationPending).values(revoked_at=first, expires_at=first))
            await db.commit()

    staged = _stage_get(monkeypatch, entity=GroupInvitationPending, competitor=competitor)
    response = await client.delete(
        f"/groups/{cast.group_id}/invitations/{pending.id}", headers=cast.admin
    )
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert response.status_code == 204, response.text
    assert (await _pending_group_row(db_session_factory)).revoked_at == first


# --- an account's deletion link, confirmed twice -------------------------------------


async def test_one_deletion_link_confirmed_twice_at_once_deletes_the_account_once_and_answers_the_second_used(
    client, capsys, db_session_factory, monkeypatch
):
    """The page's Delete my account pressed twice, or the link opened in two
    tabs and pressed in both (CK-109). The first confirm runs whole, staged
    after the second's read of the link and its person: Stripe, the consume,
    the anonymization, one commit. The second has read the link live and its
    person not yet deleted; its guarded consume finds the row spent and it
    answers `used` with nothing written — never a second run of the
    contract over a person already deleted."""
    from tests.test_account_deletion import confirm_deletion, deletion_token

    address = "twotabs@example.com"
    headers = await _signed_in_headers(client, capsys, address)
    token = await deletion_token(client, headers)
    person_id = await _person_id(db_session_factory, address)
    first: dict = {}

    async def competitor() -> None:
        first["response"] = await confirm_deletion(client, token)

    staged = _stage(monkeypatch, when=_select_from("account_deletion_requests"), competitor=competitor)
    second = await confirm_deletion(client, token)
    assert staged["fired"], "the race was not staged — the hook never fired"
    assert first["response"].status_code == 204, first["response"].text
    assert second.status_code == 409, second.text
    assert second.json()["detail"]["code"] == "used"
    async with db_session_factory() as db:
        person = await db.get(Person, person_id)
        assert person.anonymized_at is not None and person.email is None
        stamped = person.anonymized_at
    # The second wrote nothing: the first's stamp stands, and one row, spent once.
    async with db_session_factory() as db:
        assert (await db.get(Person, person_id)).anonymized_at == stamped
        rows = (await db.execute(text("SELECT consumed_at FROM account_deletion_requests"))).all()
    assert len(rows) == 1 and rows[0][0] is not None

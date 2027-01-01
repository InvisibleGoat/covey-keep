"""CK-111 — the first account (THE DESIGN C; Steven's answer to Q1, (a),
2026-12-05: the first account comes by its own small invitation).

`account_invitations` holds one address the operator typed and when it runs
out — no inviter, no IP, no token — written by `scripts/invite_first_account.py`
alone. Sign-in reads it as a third live invitation beside the gathering's and
the group's; `GET /auth/verify` stamps every live one for the address spent
in the transaction that makes the person; `purge_stale` reaps it from
`request-link` on `expires_at`. The script refuses, writing nothing, while
any account not anonymized holds an address that is not reserved: it makes
the first account and nothing after.

Migration 0042 makes the table and `magic_link_tokens.group_link_id`; the
verifier gains eight lines, each red on its plant.
"""

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.config import settings
from app.services.retention import EPHEMERAL_TABLES, PURGE_GRACE
from tests.test_account_deletion import delete_account
from tests.test_auth import ERROR_REDIRECT, LINK_RE, TOKEN_REDIRECT_RE, _verify
from tests.test_chat_schema import _planted_many
from tests.test_destruction import _verifier
from tests.test_gatherings import _signed_in_headers
from tests.test_group_membership import VERIFIER_TOTAL
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture
from tests.test_sign_up_by_invitation import INVITE_ONLY_SUBJECT, _ask

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "invite_first_account.py"
FIRST = "first.person@kinmail.net"
SECOND = "second.person@kinmail.net"

# 508 at head 0041 (CK-109); CK-111's five shape lines and three data lines.
NEW_LINES = 8

SHAPE = {
    "table": "account_invitations holds id, destination, expires_at, consumed_at (nullable) and created_at, "
    "and nothing else",
    "no_fk": "account_invitations references nothing",
    "column": "magic_link_tokens.group_link_id is nullable",
    "fk": "magic_link_tokens.group_link_id references group_links, ON DELETE SET NULL",
    "index": "index ix_magic_link_tokens_group_link_id is on magic_link_tokens (group_link_id)",
}
NORMALIZED_LABEL = "every account invitation's address is normalized"
SPENT_LABEL = "a spent account invitation was spent between its making and its running out"
WAITING_LABEL = "no account invitation waits for an address that already holds an account"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture(autouse=True)
async def _no_invitations_left(db_session_factory):
    # conftest's truncate reaches people and accounts; this table points at
    # neither, so each test here leaves it empty itself.
    yield
    async with db_session_factory() as db:
        if await db.scalar(text("SELECT to_regclass('account_invitations') IS NOT NULL")):
            await db.execute(text("DELETE FROM account_invitations"))
            await db.commit()


async def _plant_invitation(db_session_factory, address: str, *, expires_in=timedelta(days=7), consumed=False):
    async with db_session_factory() as db:
        await db.execute(
            text(
                "INSERT INTO account_invitations (id, destination, expires_at, consumed_at) "
                "VALUES (:i, :d, :e, :c)"
            ),
            {"i": uuid4(), "d": address, "e": _now() + expires_in, "c": _now() if consumed else None},
        )
        await db.commit()


async def _invitations(db_session_factory) -> list:
    async with db_session_factory() as db:
        return (
            await db.execute(
                text("SELECT destination, expires_at, consumed_at, created_at FROM account_invitations ORDER BY created_at")
            )
        ).all()


async def _people(db_session_factory) -> int:
    async with db_session_factory() as db:
        return await db.scalar(text("SELECT count(*) FROM people"))


# --- the account invitation at sign-in --------------------------------------------------


async def test_an_account_invitation_admits_the_address_and_is_spent_at_sign_up(
    client, capsys, db_session_factory
):
    await _plant_invitation(db_session_factory, FIRST)
    response, out = await _ask(client, capsys, FIRST)
    assert response.status_code == 202
    match = LINK_RE.search(out)
    assert match and INVITE_ONLY_SUBJECT not in out, out
    (row,) = await _invitations(db_session_factory)
    assert row.consumed_at is None  # asking spends nothing
    location = await _verify(client, match.group(0))
    assert TOKEN_REDIRECT_RE.match(location), location
    (row,) = await _invitations(db_session_factory)
    assert row.consumed_at is not None
    async with db_session_factory() as db:
        person_id, created = (
            await db.execute(text("SELECT id, created_at FROM people WHERE email = :e"), {"e": FIRST})
        ).one()
        # The terms recorded as everyone's are (Q1 (a)).
        assert await db.scalar(text("SELECT count(*) FROM tos_acceptances WHERE person_id = :p"), {"p": person_id}) == 1
    # Spent in the transaction that made the person: one instant.
    assert abs((row.consumed_at - created).total_seconds()) < 1


async def test_a_spent_or_run_out_account_invitation_admits_nobody(client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, FIRST, consumed=True)
    await _plant_invitation(db_session_factory, SECOND, expires_in=timedelta(seconds=-1))
    for address in (FIRST, SECOND):
        response, out = await _ask(client, capsys, address)
        assert INVITE_ONLY_SUBJECT in out and not LINK_RE.search(out), address


async def test_verify_asks_again_for_an_account_invitation(client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, FIRST)
    _, out = await _ask(client, capsys, FIRST)
    async with db_session_factory() as db:
        await db.execute(text("UPDATE account_invitations SET expires_at = now() - interval '1 second'"))
        await db.commit()
    assert await _verify(client, LINK_RE.search(out).group(0)) == ERROR_REDIRECT
    assert await _people(db_session_factory) == 0


async def test_the_reaper_takes_it_from_request_link(client, capsys, db_session_factory):
    assert "account_invitations" in EPHEMERAL_TABLES
    await _plant_invitation(db_session_factory, FIRST, expires_in=-(PURGE_GRACE + timedelta(minutes=1)))
    await _plant_invitation(db_session_factory, SECOND, expires_in=-(PURGE_GRACE - timedelta(minutes=5)))
    await _ask(client, capsys, "anyone@example.com")
    assert [row.destination for row in await _invitations(db_session_factory)] == [SECOND]


async def test_deleting_the_account_deletes_the_invitation_that_made_it(client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, FIRST)
    headers = await _signed_in_headers(client, capsys, FIRST)
    assert (await delete_account(client, headers)).status_code == 204
    assert await _invitations(db_session_factory) == []


# --- the script -------------------------------------------------------------------------


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("invite_first_account", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _answers(*replies: str):
    asked = []
    queue = list(replies)

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return queue.pop(0)

    ask.asked = asked
    return ask


async def _run(script, capsys, *replies: str) -> tuple[int, str]:
    capsys.readouterr()
    code = await script.run(ask=_answers(*replies))
    return code, capsys.readouterr().out


def _nothing_secret(out: str) -> None:
    assert settings.session_secret not in out
    assert settings.database_url.split("@")[0] not in out
    assert "covey_keep_test" not in out


async def test_the_script_writes_one_row_for_a_normalized_address(script, client, capsys, db_session_factory):
    # A reserved address's account is no real account: the guard reads past it.
    await _signed_in_headers(client, capsys, "throwaway@example.com")
    code, out = await _run(script, capsys, "  First.Person@KinMail.net ", "y")
    assert code == 0, out
    assert FIRST in out
    (row,) = await _invitations(db_session_factory)
    assert row.destination == FIRST and row.consumed_at is None
    assert timedelta(days=7) - timedelta(minutes=1) < row.expires_at - row.created_at <= timedelta(days=7) + timedelta(minutes=1)
    assert "within 7 days" in out and "sign-in link" in out
    _nothing_secret(out)
    # And the address it names signs up the usual way, and is the first.
    response, sent = await _ask(client, capsys, FIRST)
    assert TOKEN_REDIRECT_RE.match(await _verify(client, LINK_RE.search(sent).group(0)))


async def test_the_script_refuses_each_case_writing_nothing(script, client, capsys, db_session_factory):
    for replies, why in (
        (("throwaway@example.com",), "reserved"),
        (("",), "no usable address"),
        (("not an address",), "no usable address"),
        ((FIRST, "n"), "not confirmed"),
        ((FIRST, ""), "not confirmed"),
    ):
        code, out = await _run(script, capsys, *replies)
        assert code == 2, (why, out)
        assert "refused" in out, (why, out)
        assert await _invitations(db_session_factory) == [], why
        _nothing_secret(out)

    # A live invitation already waiting for that address: refused, saying when it runs out.
    await _plant_invitation(db_session_factory, FIRST, expires_in=timedelta(days=3))
    code, out = await _run(script, capsys, FIRST, "y")
    assert code == 2 and "already waiting" in out and "runs out" in out, out
    assert len(await _invitations(db_session_factory)) == 1


async def test_the_script_refuses_once_a_real_account_exists(script, client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, FIRST)
    await _signed_in_headers(client, capsys, FIRST)  # the first account, made
    code, out = await _run(script, capsys, SECOND, "y")
    assert code == 2, out
    assert "already" in out and "account" in out
    assert [row.destination for row in await _invitations(db_session_factory)] == [FIRST]
    _nothing_secret(out)


async def test_an_anonymized_account_is_no_real_account(script, client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, FIRST)
    headers = await _signed_in_headers(client, capsys, FIRST)
    assert (await delete_account(client, headers)).status_code == 204
    code, out = await _run(script, capsys, SECOND, "y")
    assert code == 0, out


def test_the_script_takes_nothing_on_the_command_line_and_names_no_logger():
    source = SCRIPT.read_text(encoding="utf-8")
    assert "sys.argv" not in source and "argparse" not in source
    assert "logging" not in source and "getLogger" not in source
    assert "INVITATION_TTL" in source


# --- migration 0042 and the verifier ----------------------------------------------------


def test_the_verifier_counts_eight_lines_more():
    # And since: CK-114's five on the photo backup (tests/test_backup.py), 521,
    # and CK-115's seven on the sign-in code (tests/test_sign_in_codes.py), 528;
    # CK-116's seven on past messages (tests/test_chat_history.py), 535; CK-117's
    # ten on the timeline (tests/test_chat_timeline.py), 545.
    assert VERIFIER_TOTAL == 508 + NEW_LINES + 5 + 7 + 7 + 10 + 47 + 7 == 599


def _assert_green() -> str:
    passed, failed, code, out = _verifier()
    assert (passed, failed, code) == (VERIFIER_TOTAL, 0, 0), out
    return out


def _assert_red(labels: list[str]) -> None:
    passed, failed, code, out = _verifier()
    assert (passed, failed, code) == (VERIFIER_TOTAL - len(labels), len(labels), 1), out
    for label in labels:
        assert f"FAIL  {label}" in out, (label, out)


async def test_0042_round_trip(db_session_factory, capsys, at_head_afterwards):
    async def shape() -> tuple:
        async with db_session_factory() as db:
            return (
                await db.scalar(text("SELECT to_regclass('account_invitations') IS NOT NULL")),
                await db.scalar(
                    text(
                        "SELECT count(*) FROM information_schema.columns "
                        "WHERE table_name = 'magic_link_tokens' AND column_name = 'group_link_id'"
                    )
                ),
            )

    assert await shape() == (True, 1)
    lines = await _migrate("downgrade", "0041", capsys)
    assert any(m.startswith("Running downgrade 0042 -> 0041") for m in lines), lines
    assert await shape() == (False, 0)
    lines = await _migrate("upgrade", "head", capsys)
    assert any(m.startswith("Running upgrade 0041 -> 0042") for m in lines), lines
    assert await shape() == (True, 1)


async def test_the_verifiers_lines_pass_and_fail_on_each_plant(client, capsys, db_session_factory):
    await _plant_invitation(db_session_factory, FIRST)
    await _signed_in_headers(client, capsys, FIRST)  # spent at sign-up
    out = _assert_green()
    for label in (*SHAPE.values(), NORMALIZED_LABEL, SPENT_LABEL, WAITING_LABEL):
        assert f"PASS  {label}" in out, (label, out)
    p = {"a": uuid4(), "first": FIRST}
    plants = (
        (
            "INSERT INTO account_invitations (id, destination, expires_at) "
            "VALUES (:a, 'Shouty@KinMail.net', now() + interval '7 days')",
            "DELETE FROM account_invitations WHERE id = :a",
            [NORMALIZED_LABEL],
        ),
        (
            "INSERT INTO account_invitations (id, destination, expires_at, consumed_at) "
            "VALUES (:a, 'early@kinmail.net', now() + interval '7 days', now() - interval '1 day')",
            "DELETE FROM account_invitations WHERE id = :a",
            [SPENT_LABEL],
        ),
        (
            "INSERT INTO account_invitations (id, destination, expires_at, consumed_at, created_at) "
            "VALUES (:a, 'late@kinmail.net', now() - interval '2 days', now() - interval '1 day', "
            "now() - interval '9 days')",
            "DELETE FROM account_invitations WHERE id = :a",
            [SPENT_LABEL],
        ),
        (
            "INSERT INTO account_invitations (id, destination, expires_at) "
            "VALUES (:a, :first, now() + interval '7 days')",
            "DELETE FROM account_invitations WHERE id = :a",
            [WAITING_LABEL],
        ),
        (
            "ALTER TABLE account_invitations ADD COLUMN invited_by uuid",
            "ALTER TABLE account_invitations DROP COLUMN invited_by",
            [SHAPE["table"]],
        ),
        (
            "ALTER TABLE account_invitations ADD COLUMN person_id uuid REFERENCES people (id)",
            "ALTER TABLE account_invitations DROP COLUMN person_id",
            [SHAPE["table"], SHAPE["no_fk"]],
        ),
        (
            "ALTER TABLE magic_link_tokens DROP CONSTRAINT fk_magic_link_tokens_group_link_id; "
            "ALTER TABLE magic_link_tokens ADD CONSTRAINT fk_magic_link_tokens_group_link_id "
            "FOREIGN KEY (group_link_id) REFERENCES group_links (id) ON DELETE CASCADE",
            "ALTER TABLE magic_link_tokens DROP CONSTRAINT fk_magic_link_tokens_group_link_id; "
            "ALTER TABLE magic_link_tokens ADD CONSTRAINT fk_magic_link_tokens_group_link_id "
            "FOREIGN KEY (group_link_id) REFERENCES group_links (id) ON DELETE SET NULL",
            [SHAPE["fk"]],
        ),
        (
            "ALTER TABLE magic_link_tokens DROP COLUMN group_link_id",
            "ALTER TABLE magic_link_tokens ADD COLUMN group_link_id uuid; "
            "ALTER TABLE magic_link_tokens ADD CONSTRAINT fk_magic_link_tokens_group_link_id "
            "FOREIGN KEY (group_link_id) REFERENCES group_links (id) ON DELETE SET NULL; "
            "CREATE INDEX ix_magic_link_tokens_group_link_id ON magic_link_tokens (group_link_id)",
            [SHAPE["column"], SHAPE["fk"], SHAPE["index"]],
        ),
        (
            "DROP INDEX ix_magic_link_tokens_group_link_id",
            "CREATE INDEX ix_magic_link_tokens_group_link_id ON magic_link_tokens (group_link_id)",
            [SHAPE["index"]],
        ),
    )
    for plant, undo, labels in plants:
        async with _planted_many(db_session_factory, plant, undo, p):
            _assert_red(labels)
    _assert_green()

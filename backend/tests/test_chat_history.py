"""Past messages (CK-116; migration 0045; decisions/2026-11-21-the-chat-who-
reads-it-and-what-it-keeps.md §3 as amended; Steven's approval of 2026-12-24,
Q1 (a)): a group setting, the admin's alone, that lets every member read the
group's chat from its first message.

- **THE SETTING** is `groups.chat_history_opened_at` with who opened it: both
  or neither, NULL the default, nothing backfilled. `PUT
  /groups/{id}/chat-history` is RESERVED: a co-admin, a member, a former
  member and a stranger each draw the group's 404. A change writes the columns
  and ONE line in the chat, in one transaction under the group's row lock; the
  same value again writes nothing.
- **WHAT A MEMBER MAY READ** is one definition, read fresh at every request:
  the whole chat while it is open, and otherwise from their joining.
  Membership is still the only door.
- **WHAT IS NEW** stays from the day they joined, open or not: the unread
  count, the first unread, where the chat opens, and the dot.

The surface is frontend/src/routes/past-messages.test.tsx.
"""

import ast
import asyncio
import logging
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.test_account_deletion import delete_account
from tests.test_chat import (
    JOINER,
    LATER,
    _answer,
    _bodies,
    _by_id,
    _chat_api,
    _code,
    _gread,
    _gsend,
    _kinds,
    _missing_message,
    _plant_message,
    _remove_message,
    _sent,
)
from tests.test_chat_container import (
    _approve_joiner,
    _container,
    _containers,
    _invite_and_accept,
    _make_older,
)
from tests.test_chat_reading import _gmark, _new
from tests.test_chat_schema import _assert_green, _assert_red, _planted_many
from tests.test_double_requests import _until_the_route_waits_or_finishes
from tests.test_gatherings import _account_for, _signed_in_headers
from tests.test_group_membership import (
    ADMIN,
    MEMBER,
    VERIFIER_TOTAL,
    _add_member,
    _appoint,
    _cast,
    _detail,
    _group_404,
    _hand_over,
    _leave,
    _person_id,
    _remove,
)
from tests.test_groups import BODY_KEYS, MISSING
from tests.test_member_places import _extra_member
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture

APP = Path(__file__).resolve().parents[1] / "app"

SHAPE = {
    "when": "groups.chat_history_opened_at is nullable",
    "who": "groups.chat_history_opened_by_person_id is nullable",
    "target": "groups.chat_history_opened_by_person_id references people",
    "rule": "groups.chat_history_opened_by_person_id has no delete rule (nothing cascades from a person)",
    "check": "CHECK ck_groups_chat_history_both_or_neither exists",
}
DATA = {
    "place": "every line about a chat's past messages sits in its group's container",
    "agree": "a group's past messages are open exactly when its chat's newest line about them says so",
}
NEW_LINES = len(SHAPE) + len(DATA)


# --- helpers -----------------------------------------------------------------------


async def _put(client, headers, group_id: str, on):
    return await client.put(f"/groups/{group_id}/chat-history", json={"on": on}, headers=headers)


async def _set(client, headers, group_id: str, on: bool) -> dict:
    response = await _put(client, headers, group_id, on)
    assert response.status_code == 200, response.text
    assert response.json()["chat_history_open"] is on
    return response.json()


async def _setting(db_session_factory, group_id: str) -> tuple:
    async with db_session_factory() as db:
        return tuple(
            (
                await db.execute(
                    text(
                        "SELECT chat_history_opened_at, chat_history_opened_by_person_id, updated_at "
                        "FROM groups WHERE id = :g"
                    ),
                    {"g": UUID(group_id)},
                )
            ).one()
        )


async def _lines(db_session_factory, group_id: str) -> list[tuple]:
    """(kind, author, instant, body) of every line about past messages."""
    async with db_session_factory() as db:
        return [
            tuple(row)
            for row in await db.execute(
                text(
                    "SELECT p.kind::text, p.author_person_id, p.created_at, p.body FROM posts p "
                    "JOIN gatherings g ON g.id = p.gathering_id "
                    "WHERE g.owning_group_id = :g AND g.gathering_type::text = 'group_media' "
                    "AND p.kind::text LIKE 'chat_history_%' ORDER BY p.created_at, p.id"
                ),
                {"g": UUID(group_id)},
            )
        ]


async def _ago(db_session_factory, container: str, address: str, body: str, ago: str) -> str:
    return await _plant_message(db_session_factory, container, address, body, at=f"now() - interval '{ago}'")


async def _cursor(db_session_factory, post_id: str) -> str:
    async with db_session_factory() as db:
        at = await db.scalar(text("SELECT created_at FROM posts WHERE id = :p"), {"p": UUID(post_id)})
    return _chat_api()._cursor_of(at, UUID(post_id))


# --- who may change it ----------------------------------------------------------------


async def test_only_the_admin_changes_it_and_everyone_else_draws_the_groups_404(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    former, former_membership, _ = await _extra_member(client, capsys, db_session_factory, cast, LATER)
    assert (await _remove(client, cast.admin, cast.group_id, former_membership)).status_code == 204
    seats = {"co-admin": cast.co_admin, "member": cast.member, "former member": former, "stranger": cast.stranger}
    # Open first: the 404 is the seat's, never the route's.
    await _set(client, cast.admin, cast.group_id, True)
    stood = await _setting(db_session_factory, cast.group_id)
    assert stood[0] is not None
    for name, headers in seats.items():
        for on in (True, False):
            refused = await _put(client, headers, cast.group_id, on)
            assert (refused.status_code, refused.content) == await _group_404(client, headers), name
    assert await _setting(db_session_factory, cast.group_id) == stood
    await _set(client, cast.admin, cast.group_id, False)
    for name, headers in seats.items():
        refused = await _put(client, headers, cast.group_id, True)
        assert (refused.status_code, refused.content) == await _group_404(client, headers), name
    assert await _setting(db_session_factory, cast.group_id) == (None, None, None)
    assert len(await _lines(db_session_factory, cast.group_id)) == 2
    # A missing group, and nobody signed in.
    missing = await _put(client, cast.admin, MISSING, True)
    assert (missing.status_code, missing.content) == await _group_404(client, cast.admin)
    assert (await client.put(f"/groups/{cast.group_id}/chat-history", json={"on": True})).status_code == 401


async def test_the_body_is_exactly_one_strict_boolean(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    path = f"/groups/{cast.group_id}/chat-history"
    for body in ({}, {"on": 1}, {"on": "true"}, {"on": None}, {"on": True, "since": "2026-01-01"}, []):
        refused = await client.put(path, json=body, headers=cast.admin)
        assert refused.status_code == 422, (body, refused.text)
    assert await _setting(db_session_factory, cast.group_id) == (None, None, None)
    assert await _lines(db_session_factory, cast.group_id) == []


# --- the change, its line, and the bodies ---------------------------------------------


async def test_opening_and_closing_each_write_the_setting_and_one_line_and_a_repeat_writes_nothing(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    admin = await _person_id(db_session_factory, ADMIN)
    detail = (await _detail(client, cast.member, cast.group_id)).json()
    assert detail["chat_history_open"] is False and set(detail) == BODY_KEYS

    opened = await _set(client, cast.admin, cast.group_id, True)
    assert set(opened) == BODY_KEYS and opened["caller_role"] == "admin" and opened["member_count"] == 3
    at, by, updated = await _setting(db_session_factory, cast.group_id)
    assert by == admin and updated is None  # who can read is not an edit of the group
    assert await _lines(db_session_factory, cast.group_id) == [("chat_history_opened", admin, at, None)]

    # The same value again: the same instant, no second line.
    await _set(client, cast.admin, cast.group_id, True)
    assert await _setting(db_session_factory, cast.group_id) == (at, by, None)
    assert len(await _lines(db_session_factory, cast.group_id)) == 1

    await _set(client, cast.admin, cast.group_id, False)
    assert await _setting(db_session_factory, cast.group_id) == (None, None, None)
    await _set(client, cast.admin, cast.group_id, False)
    kinds = [line[0] for line in await _lines(db_session_factory, cast.group_id)]
    assert kinds == ["chat_history_opened", "chat_history_closed"]

    # Opened again: a new instant and a third line, in the order they happened.
    await _set(client, cast.admin, cast.group_id, True)
    lines = await _lines(db_session_factory, cast.group_id)
    assert [line[0] for line in lines] == ["chat_history_opened", "chat_history_closed", "chat_history_opened"]
    assert (await _setting(db_session_factory, cast.group_id))[0] == lines[-1][2] > at


async def test_every_member_reads_the_state_and_the_lines_and_never_who_or_when(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    await _set(client, cast.admin, cast.group_id, True)
    for headers in (cast.admin, cast.co_admin, cast.member):
        detail = (await _detail(client, headers, cast.group_id)).json()
        listed = (await client.get("/groups", headers=headers)).json()["groups"]
        (listed,) = [group for group in listed if group["id"] == cast.group_id]
        for body in (detail, listed):
            assert body["chat_history_open"] is True and set(body) == BODY_KEYS
        (line,) = (await _answer(await _gread(client, headers, cast.group_id)))["items"]
        assert (line["kind"], line["body"], line["removed"], line["reactions"]) == ("chat_history_opened", None, None, [])
        assert line["author"] == {"display_name": "admin", "is_self": headers is cast.admin}
    renamed = await client.patch(f"/groups/{cast.group_id}", json={"name": "Finches"}, headers=cast.co_admin)
    assert renamed.json()["chat_history_open"] is True
    created = await client.post("/groups", json={"name": "Another", "group_type": "HOUSEHOLD"}, headers=cast.admin)
    assert created.status_code == 201 and created.json()["chat_history_open"] is False


async def test_a_line_about_past_messages_takes_no_reaction_and_can_never_be_removed(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    await _set(client, cast.admin, cast.group_id, True)
    (line,) = (await _answer(await _gread(client, cast.admin, cast.group_id)))["items"]
    removed = await _remove_message(client, cast.admin, line["id"])
    assert removed.status_code == 409 and _code(removed) == "not_a_message"
    reacted = await client.put(
        f"/messages/{line['id']}/reactions", json={"kind": "like", "on": True}, headers=cast.member
    )
    assert reacted.status_code == 409 and _code(reacted) == "not_a_message"
    # Nor is it ever something new for anyone.
    assert (await _new(client, cast.member))["groups"] == []


async def test_the_first_press_makes_an_older_groups_chat(client, capsys, db_session_factory):
    """A group made before CK-102 whose chat nobody has opened has no
    container: the press makes it, with its line, in the one transaction."""
    cast = await _cast(client, capsys, db_session_factory)
    await _make_older(db_session_factory, cast.group_id)
    await _set(client, cast.admin, cast.group_id, False)  # already so: makes nothing
    assert await _containers(db_session_factory, cast.group_id) == []
    await _set(client, cast.admin, cast.group_id, True)
    assert len(await _containers(db_session_factory, cast.group_id)) == 1
    assert [line[0] for line in await _lines(db_session_factory, cast.group_id)] == ["chat_history_opened"]
    assert _kinds(await _answer(await _gread(client, cast.member, cast.group_id))) == ["chat_history_opened"]


async def test_handing_over_and_the_openers_deletion_change_nothing(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    await _set(client, cast.admin, cast.group_id, True)
    stood = await _setting(db_session_factory, cast.group_id)
    assert (await _hand_over(client, cast.admin, cast.group_id, cast.member_membership)).status_code == 200
    assert await _setting(db_session_factory, cast.group_id) == stood
    # The former admin is an ordinary member now.
    refused = await _put(client, cast.admin, cast.group_id, False)
    assert (refused.status_code, refused.content) == await _group_404(client, cast.admin)
    assert (await delete_account(client, cast.admin)).status_code == 204
    assert await _setting(db_session_factory, cast.group_id) == stood
    (line,) = (await _answer(await _gread(client, cast.co_admin, cast.group_id)))["items"]
    assert line["author"] == {"display_name": "a former member", "is_self": False}
    # The new admin closes it.
    await _set(client, cast.member, cast.group_id, False)
    _assert_green()


# --- what a member may read --------------------------------------------------------------


async def test_a_late_joiner_reads_the_past_on_every_route_while_it_is_open_and_on_none_before_or_after(
    client, capsys, db_session_factory
):
    """Every route a member reaches a message by, closed, open and closed
    again: the first read, the open read, the page back, the page on, the
    poll, how far they have read, a reaction, who reacted, and removing."""
    cast = await _cast(client, capsys, db_session_factory)
    gid = cast.group_id
    container = await _container(db_session_factory, gid)
    oldest = await _ago(db_session_factory, container, MEMBER, "The very first", "20 days")
    past = await _ago(db_session_factory, container, MEMBER, "Before you came", "10 days")
    later, _, _ = await _extra_member(client, capsys, db_session_factory, cast, LATER)
    mine = await _sent(await _gsend(client, later, gid, "Hello from the new one"))
    back = await _cursor(db_session_factory, mine["id"])
    on = await _cursor(db_session_factory, oldest)
    no_message = await _missing_message(client, later)

    async def reached() -> dict[str, bool]:
        answers = {
            "first": await _answer(await _gread(client, later, gid)),
            "open": await _answer(await _gread(client, later, gid, open="true")),
            "before": await _answer(await _gread(client, later, gid, before=back)),
            "after": await _answer(await _gread(client, later, gid, after=on)),
            "poll": await _answer(await _gread(client, later, gid, since="2026-01-01T00:00:00Z")),
        }
        found = {name: past in _by_id(answer) for name, answer in answers.items()}
        for name, answer in answers.items():  # never a hint of it where it isn't shown
            assert found[name] or "Before you came" not in str(answer)
            assert answer.get("older") is None and past not in answer.get("removed", []), name
        assert mine["id"] in _by_id(answers["first"])
        marked = await _gmark(client, later, gid, past)
        reacted = await client.put(f"/messages/{past}/reactions", json={"kind": "heart", "on": True}, headers=later)
        who = await client.get(f"/messages/{past}/reactions", headers=later)
        found |= {
            "mark": marked.status_code == 204,
            "react": reacted.status_code == 200,
            "who reacted": who.status_code == 200,
        }
        for response in (marked, reacted, who):
            assert response.is_success or (response.status_code, response.content) == no_message
        # Someone else's message is never theirs to remove, in any state.
        gone = await _remove_message(client, later, past)
        assert (gone.status_code, gone.content) == no_message
        return found

    everywhere = {"first", "open", "before", "after", "poll", "mark", "react", "who reacted"}
    assert await reached() == dict.fromkeys(everywhere, False)
    await _set(client, cast.admin, gid, True)
    assert await reached() == dict.fromkeys(everywhere, True)
    whole = await _answer(await _gread(client, later, gid))
    assert _bodies(whole) == ["The very first", "Before you came", "Hello from the new one"]
    # Sending is as it was, and the pages back stop at the very first.
    await _sent(await _gsend(client, later, gid, "And again"))
    seen, page = [], await _answer(await _gread(client, later, gid, limit=2))
    while True:
        seen = _bodies(page) + seen
        if page["older"] is None:
            break
        page = await _answer(await _gread(client, later, gid, limit=2, before=page["older"]))
    assert seen == ["The very first", "Before you came", "Hello from the new one", "And again"]
    await _set(client, cast.admin, gid, False)
    assert await reached() == dict.fromkeys(everywhere, False)


async def test_open_or_not_a_former_member_and_a_stranger_read_nothing(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    said = await _sent(await _gsend(client, cast.member, cast.group_id, "Before I go"))
    assert (await _leave(client, cast.member, cast.group_id)).status_code == 204
    await _set(client, cast.admin, cast.group_id, True)
    for headers in (cast.member, cast.stranger):
        for response in (
            await _gread(client, headers, cast.group_id),
            await _gread(client, headers, cast.group_id, open="true"),
            await _gsend(client, headers, cast.group_id, "Still here?"),
            await _gmark(client, headers, cast.group_id, said["id"]),
        ):
            assert (response.status_code, response.content) == await _group_404(client, headers)
        gone = await _remove_message(client, headers, said["id"])
        assert (gone.status_code, gone.content) == await _missing_message(client, headers)
        assert (await _new(client, headers))["groups"] == []


async def test_coming_back_is_a_new_window_closed_and_the_whole_chat_open(client, capsys, db_session_factory):
    """Their own words from before included: closed they are not even theirs
    to delete, and open they are."""
    cast = await _cast(client, capsys, db_session_factory)
    said = await _sent(await _gsend(client, cast.member, cast.group_id, "Before I go"))
    assert (await _leave(client, cast.member, cast.group_id)).status_code == 204
    await _sent(await _gsend(client, cast.admin, cast.group_id, "While you were away"))
    await _add_member(db_session_factory, cast.group_id, MEMBER)
    assert _bodies(await _answer(await _gread(client, cast.member, cast.group_id))) == []
    refused = await _remove_message(client, cast.member, said["id"])
    assert (refused.status_code, refused.content) == await _missing_message(client, cast.member)
    await _set(client, cast.admin, cast.group_id, True)
    answer = await _answer(await _gread(client, cast.member, cast.group_id))
    assert _bodies(answer) == ["Before I go", "While you were away"]
    assert answer["items"][0]["author"]["is_self"] is True
    assert (await _new(client, cast.member))["groups"] == []  # still nothing new to them
    assert (await _remove_message(client, cast.member, said["id"])).status_code == 204


async def test_the_people_who_run_the_group_see_a_held_message_from_before_they_joined_only_while_open(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    held = await _sent(await _gsend(client, cast.member, cast.group_id, "Early words"))
    plain = await _sent(await _gsend(client, cast.member, cast.group_id, "Early and live"))
    later, later_membership, _ = await _extra_member(client, capsys, db_session_factory, cast, LATER)
    assert (await _appoint(client, cast.admin, cast.group_id, later_membership)).status_code == 201
    assert (await _remove_message(client, cast.admin, held["id"])).status_code == 204
    missing = await _missing_message(client, later)

    async def closed() -> None:
        answer = await _answer(await _gread(client, later, cast.group_id))
        assert answer["may_moderate"] is True and not {held["id"], plain["id"]} & set(_by_id(answer))
        for message in (held, plain):
            refused = await _remove_message(client, later, message["id"])
            assert (refused.status_code, refused.content) == missing

    await closed()
    await _set(client, cast.admin, cast.group_id, True)
    shown = _by_id(await _answer(await _gread(client, later, cast.group_id)))
    assert shown[held["id"]]["body"] == "Early words" and shown[held["id"]]["removed"]["by"] == "admin"
    already = await _remove_message(client, later, held["id"])
    assert already.status_code == 409 and _code(already) == "already_removed"
    # An ordinary member never sees a held one, open or not.
    assert held["id"] not in _by_id(await _answer(await _gread(client, cast.member, cast.group_id)))
    await _set(client, cast.admin, cast.group_id, False)
    await closed()
    await _set(client, cast.admin, cast.group_id, True)
    assert (await _remove_message(client, later, plain["id"])).status_code == 204


# --- what is new stays from the day they joined --------------------------------------------


async def test_opening_the_past_makes_nothing_new_for_anyone(client, capsys, db_session_factory):
    """The count, the first unread, where the chat opens and the dot, for a
    late joiner who has read to a place, and for one who has never opened it."""
    cast = await _cast(client, capsys, db_session_factory)
    gid = cast.group_id
    container = await _container(db_session_factory, gid)
    past = [await _ago(db_session_factory, container, MEMBER, f"Past {n}", f"{20 - n} days") for n in range(3)]
    later, _, _ = await _extra_member(client, capsys, db_session_factory, cast, LATER)
    never, _, _ = await _extra_member(client, capsys, db_session_factory, cast, JOINER)

    # Neither has anything new: what came before them is not theirs to have missed.
    for on in (None, True):
        if on:
            await _set(client, cast.admin, gid, True)
        for headers in (later, never):
            assert (await _new(client, headers))["groups"] == [], on
            answer = await _answer(await _gread(client, headers, gid, open="true"))
            assert (answer["first_unread"], answer["unread"]) == (None, 0), on

    # Open, a person can go back and read an old one: their place is there,
    # and what lies between it and their joining is still not new.
    assert (await _gmark(client, later, gid, past[0])).status_code == 204
    assert (await _new(client, later))["groups"] == []
    answer = await _answer(await _gread(client, later, gid, open="true"))
    assert (answer["first_unread"], answer["unread"]) == (None, 0)

    fresh = await _sent(await _gsend(client, cast.member, gid, "New to everyone"))
    for on in (True, False):
        await _set(client, cast.admin, gid, on)
        for headers in (later, never):
            assert (await _new(client, headers))["groups"] == [gid], on
        answer = await _answer(await _gread(client, later, gid, open="true"))
        assert (answer["first_unread"], answer["unread"]) == (fresh["id"], 1), on
        # Where it opens is the same message; what is above it follows the reading window.
        assert (past[2] in _by_id(answer)) is on
    # Someone never in it before opens at the newest, as ever.
    answer = await _answer(await _gread(client, never, gid, open="true"))
    assert (answer["first_unread"], answer["unread"]) == (None, 0)


async def test_joining_while_it_is_open_by_either_way_in(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    await _sent(await _gsend(client, cast.member, cast.group_id, "Before you came"))
    await _set(client, cast.admin, cast.group_id, True)
    first = await _signed_in_headers(client, capsys, JOINER)
    await _approve_joiner(client, capsys, cast.admin, cast.group_id, first)
    second = await _signed_in_headers(client, capsys, LATER)
    await _invite_and_accept(client, capsys, cast.admin, cast.group_id, LATER, second)
    for headers in (first, second):
        answer = await _answer(await _gread(client, headers, cast.group_id, open="true"))
        assert _bodies(answer) == ["Before you came"]
        assert _kinds(answer) == ["message", "chat_history_opened", "joined", "joined"]
        assert (answer["unread"], (await _new(client, headers))["groups"]) == (0, [])


# --- two at once ----------------------------------------------------------------------------


async def _race(client, db_session_factory, cast, on: bool, statements: list[tuple[str, dict]]):
    """The group's row held by a second session that has already written its
    change and not committed it; the route's press then runs, must WAIT on
    that lock, and goes on once the other commits."""
    async with db_session_factory() as competitor:
        await competitor.execute(text("SELECT id FROM groups WHERE id = :g FOR UPDATE"), {"g": UUID(cast.group_id)})
        for sql, params in statements:
            await competitor.execute(text(sql), params)
        route = asyncio.create_task(_put(client, cast.admin, cast.group_id, on))
        try:
            seen = await _until_the_route_waits_or_finishes(db_session_factory, route)
        finally:
            await competitor.commit()
    response = await route
    assert seen == "waiting", f"the route never waited on the group's lock ({seen})"
    return response


async def test_two_presses_at_once_make_one_change_and_one_line(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    admin = await _person_id(db_session_factory, ADMIN)
    container = UUID(await _container(db_session_factory, cast.group_id))
    response = await _race(
        client,
        db_session_factory,
        cast,
        True,
        [
            (
                "UPDATE groups SET chat_history_opened_at = now(), chat_history_opened_by_person_id = :a WHERE id = :g",
                {"a": admin, "g": UUID(cast.group_id)},
            ),
            (
                "INSERT INTO posts (gathering_id, author_person_id, kind, publication_state) "
                "VALUES (:c, :a, 'chat_history_opened', 'live')",
                {"a": admin, "c": container},
            ),
        ],
    )
    assert response.status_code == 200 and response.json()["chat_history_open"] is True
    assert len(await _lines(db_session_factory, cast.group_id)) == 1
    # And through the route alone, both ways.
    for on, expected in ((False, 2), (True, 3)):
        both = await asyncio.gather(*[_put(client, cast.admin, cast.group_id, on) for _ in range(2)])
        assert [r.status_code for r in both] == [200, 200]
        assert {r.json()["chat_history_open"] for r in both} == {on}
        assert len(await _lines(db_session_factory, cast.group_id)) == expected
    _assert_green()


async def test_a_press_that_waited_out_a_hand_over_is_the_groups_404_and_writes_nothing(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    member = await _person_id(db_session_factory, MEMBER)
    response = await _race(
        client,
        db_session_factory,
        cast,
        True,
        [("UPDATE groups SET admin_person_id = :m WHERE id = :g", {"m": member, "g": UUID(cast.group_id)})],
    )
    assert (response.status_code, response.content) == await _group_404(client, cast.admin)
    assert (await _setting(db_session_factory, cast.group_id))[:2] == (None, None)
    assert await _lines(db_session_factory, cast.group_id) == []


# --- one definition --------------------------------------------------------------------------


def test_a_membership_is_compared_with_a_post_in_one_place_alone():
    """`Membership.created_at` is named beside a post in api/chat.py's reading
    window, in what is new (services/chat_news.py since CK-119, asked by the
    API and by the worker's alerts alike), in the timeline's one, and nowhere
    else in the app: whether the group's chat could have shown a gathering's
    message as it was passed (CK-117). Beside a photo (CK-118), that same one,
    and what is new in a group's chat. Another would
    be a place that never hears of an open chat, or one that calls the past
    new."""
    found = set()
    for path in APP.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            named = {
                (node.value.id, node.attr)
                for node in ast.walk(function)
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            }
            beside_a_post = path.name in ("chat.py", "chat_timeline.py", "chat_news.py") or any(
                owner in ("Post", "Media") for owner, _ in named
            )
            if ("Membership", "created_at") in named and beside_a_post:
                found.add(f"{path.name}::{function.name}")
    assert found == {
        "chat.py::_window_of",
        "chat_news.py::since_joining",
        "chat_timeline.py::_passed_in_the_groups_chat",
        "chat_news.py::photo_new_in_the_group",
    }


async def test_nothing_about_it_is_logged(client, capsys, db_session_factory, caplog):
    cast = await _cast(client, capsys, db_session_factory)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        await _set(client, cast.admin, cast.group_id, True)
        await _set(client, cast.admin, cast.group_id, False)
    assert [record for record in caplog.records if record.name.startswith("covey-keep")] == []


# --- migration 0045 and the verifier ------------------------------------------------------------

SIX_KINDS = [
    "message",
    "joined",
    "outside_invitations_on",
    "outside_invitations_off",
    "chat_history_opened",
    "chat_history_closed",
]


async def _shape(db_session_factory) -> dict:
    async with db_session_factory() as db:

        async def column(sql: str) -> list:
            return list((await db.execute(text(sql))).scalars())

        return {
            "head": (await column("SELECT version_num FROM alembic_version"))[0],
            "columns": set(
                await column(
                    "SELECT column_name || ' ' || is_nullable || ' ' || data_type FROM information_schema.columns "
                    "WHERE table_name = 'groups' AND column_name LIKE 'chat_history%'"
                )
            ),
            "constraints": set(
                await column(
                    "SELECT conname || ' ' || trim(confdeltype::text) FROM pg_constraint "
                    "WHERE conrelid = 'groups'::regclass AND conname LIKE '%chat_history%'"
                )
            ),
            "labels": await column(
                "SELECT enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
                "WHERE t.typname = 'post_kind' ORDER BY enumsortorder"
            ),
        }


async def test_0045_round_trip_closes_every_chat_deletes_its_lines_and_leaves_the_labels(
    client, capsys, db_session_factory, at_head_afterwards
):
    cast = await _cast(client, capsys, db_session_factory)
    await _sent(await _gsend(client, cast.member, cast.group_id, "Kept through"))
    for on in (True, False, True):
        await _set(client, cast.admin, cast.group_id, on)
    head = await _shape(db_session_factory)
    assert head == {
        "head": "0048",
        "columns": {
            "chat_history_opened_at YES timestamp with time zone",
            "chat_history_opened_by_person_id YES uuid",
        },
        "constraints": {
            "ck_groups_chat_history_both_or_neither ",
            "fk_groups_chat_history_opened_by_person_id a",
        },
        "labels": SIX_KINDS,
    }

    lines = await _migrate("downgrade", "0044", capsys)
    assert any(m.startswith("Running downgrade 0045 -> 0044") for m in lines), lines
    assert any(m.startswith("0045 downgrade deleted 3 line(s)") for m in lines), lines
    down = await _shape(db_session_factory)
    assert down == {"head": "0044", "columns": set(), "constraints": set(), "labels": SIX_KINDS}
    async with db_session_factory() as db:
        assert (await db.execute(text("SELECT kind::text, body FROM posts"))).all() == [("message", "Kept through")]

    lines = await _migrate("upgrade", "head", capsys)
    assert any(m.startswith("Running upgrade 0044 -> 0045") for m in lines), lines
    assert await _shape(db_session_factory) == head
    # Every group closed, nothing backfilled.
    assert (await _detail(client, cast.member, cast.group_id)).json()["chat_history_open"] is False
    _assert_green()


def test_the_verifier_counts_seven_lines_more():
    assert VERIFIER_TOTAL == 528 + NEW_LINES + 10 + 47 + 7 == 599


async def test_the_verifiers_lines_pass_and_each_fails_on_its_plant(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    other = await client.post("/groups", json={"name": "Another", "group_type": "HOUSEHOLD"}, headers=cast.admin)
    other_id = other.json()["id"]
    await _set(client, cast.admin, cast.group_id, True)
    await _set(client, cast.admin, other_id, True)
    await _set(client, cast.admin, other_id, False)
    out = _assert_green()
    for label in (*SHAPE.values(), *DATA.values()):
        assert any(row.startswith(f"PASS  {label}") for row in out.splitlines()), label

    at, by, _ = await _setting(db_session_factory, cast.group_id)
    async with db_session_factory() as db:
        account = (await _account_for(db, ADMIN)).id
    params = {
        "g": UUID(cast.group_id),
        "o": UUID(other_id),
        "d": UUID(await _container(db_session_factory, other_id)),
        "p": by,
        "at": at,
        "acct": account,
    }
    drop = "ALTER TABLE groups DROP CONSTRAINT fk_groups_chat_history_opened_by_person_id"
    add = (
        "ALTER TABLE groups ADD CONSTRAINT fk_groups_chat_history_opened_by_person_id "
        "FOREIGN KEY (chat_history_opened_by_person_id) REFERENCES people (id)"
    )
    plants = [
        (["target", "rule"], drop, add),
        (["rule"], f"{drop}; {add} ON DELETE CASCADE", f"{drop}; {add}"),
        (
            ["check"],
            "ALTER TABLE groups RENAME CONSTRAINT ck_groups_chat_history_both_or_neither TO ck_groups_planted",
            "ALTER TABLE groups RENAME CONSTRAINT ck_groups_planted TO ck_groups_chat_history_both_or_neither",
        ),
        # The closed group's `closed` line in a gathering of its own: out of
        # its container, and the newest left there says opened.
        (
            ["place", "agree"],
            "INSERT INTO gatherings (id, created_by_account_id, gathering_type, title, publication_state) "
            "VALUES ('c1160000-0000-4000-8000-0000000000aa', :acct, 'potluck', 'Elsewhere', 'live'); "
            "UPDATE posts SET gathering_id = 'c1160000-0000-4000-8000-0000000000aa' "
            "WHERE gathering_id = :d AND kind = 'chat_history_closed'",
            "UPDATE posts SET gathering_id = :d WHERE gathering_id = 'c1160000-0000-4000-8000-0000000000aa'; "
            "DELETE FROM gatherings WHERE id = 'c1160000-0000-4000-8000-0000000000aa'",
        ),
        # Open under a newest line that says closed; and closed under one that says opened.
        (
            ["agree"],
            "UPDATE groups SET chat_history_opened_at = now(), chat_history_opened_by_person_id = :p WHERE id = :o",
            "UPDATE groups SET chat_history_opened_at = NULL, chat_history_opened_by_person_id = NULL WHERE id = :o",
        ),
        (
            ["agree"],
            "UPDATE groups SET chat_history_opened_at = NULL, chat_history_opened_by_person_id = NULL WHERE id = :g",
            "UPDATE groups SET chat_history_opened_at = :at, chat_history_opened_by_person_id = :p WHERE id = :g",
        ),
    ]
    every = {**SHAPE, **DATA}
    for keys, plant, undo in plants:
        async with _planted_many(db_session_factory, plant, undo, params):
            _assert_red([every[key] for key in keys])
    _assert_green()


async def test_the_verifiers_column_lines_fail_where_a_column_can_not_be_empty(db_session_factory):
    """On a database with no groups, so a NOT NULL can be planted."""
    for column, key in (("chat_history_opened_at", "when"), ("chat_history_opened_by_person_id", "who")):
        async with _planted_many(
            db_session_factory,
            f"ALTER TABLE groups ALTER COLUMN {column} SET NOT NULL",
            f"ALTER TABLE groups ALTER COLUMN {column} DROP NOT NULL",
            {},
        ):
            _assert_red([SHAPE[key]])


async def test_the_check_refuses_half_a_setting(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    async with db_session_factory() as db:
        with pytest.raises(IntegrityError, match="ck_groups_chat_history_both_or_neither"):
            await db.execute(
                text("UPDATE groups SET chat_history_opened_at = now() WHERE id = :g"), {"g": UUID(cast.group_id)}
            )

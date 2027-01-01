"""The family chat is the timeline (CK-117; migration 0046; decisions/2026-11-21-
the-chat-who-reads-it-and-what-it-keeps.md §14; Steven's decisions of
2026-12-26, Q1 (a) and Q2 (a)).

A group's chat shows, beside its own, the live messages of every gathering of
the group whose own chat the reader can read, in one order of time.

- **LEFT OUT MEANS NO TRACE**, the pin that matters most: every answer a
  left-out member gets, byte for byte, is what it was before the gathering
  existed. A member who only sees its photos gets no message and no link.
- **HIDDEN** (anyone left out): the people who can read it get a link — where,
  when and whether it is new there — and never its words, its writer or a
  reaction, the host included. In full only if it was not hidden as it was
  sent AND is not hidden now, the stamp written under the gathering's lock.
- **ONE ROW, TWO PLACES**: deleted, removed or reacted to in one, it is so in
  both; Remove is the gathering's people's, never the group's admin's.
- **READ ONCE**: unread only past both reading places, the main chat's counting
  only for what could already be read there as it was passed.
- **PHOTOS** beside the messages, one entry a run, by range; what makes one new
  is tests/test_chat_new_photos.py's (CK-118).

The surface is frontend/src/routes/chat-timeline.test.tsx.
"""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Insert, text
from sqlalchemy.exc import IntegrityError

from app.models.enums import MediaFailureReason, MediaStatus, PublicationState
from tests.test_account_deletion import delete_account
from tests.test_chat import (
    JOINER,
    _answer,
    _bodies,
    _by_id,
    _chat_api,
    _gread,
    _gsend,
    _invite_into_group,
    _kinds,
    _missing_message,
    _remove_message,
    _sent,
    _xread,
    _xsend,
)
from tests.test_chat_container import _container, _invite_and_accept
from tests.test_chat_history import _set as _set_history
from tests.test_chat_reading import _gmark, _marked, _new, _xmark
from tests.test_chat_schema import _assert_green, _assert_red, _planted_many
from tests.test_double_requests import _until_the_route_waits_or_finishes
from tests.test_gatherings import _create as _create_standalone
from tests.test_gatherings import _signed_in_headers
from tests.test_group_gatherings import _create_in_group, _invitation_id
from tests.test_group_media import _photo
from tests.test_group_membership import ADMIN, MEMBER, VERIFIER_TOTAL, _cast, _group_404, _leave, _person_id
from tests.test_groups import MISSING
from tests.test_member_places import _extra_member, _put_place
from tests.test_outside_invitations import _let_in, _off, _on
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture
from tests.test_race_backstops import _stage

INVITED = "ingrid@example.com"
CO_HOST = "cohost@example.com"
SHARER = "sharer@example.com"  # sees the photos alone
EXCLUDED = "excluded@example.com"  # kept a surprise
OUTSIDER = "outsider@example.com"

SHAPE = {
    "stamp": "posts.hidden_when_sent is nullable",
    "stamp_check": "CHECK ck_posts_hidden_stamp_on_a_message exists",
    "shown": "gatherings.shown_again_at is nullable",
    "one_id": "chat_timeline.id is NOT NULL",
    "one_start": "chat_timeline.starts_at is NOT NULL",
    "one_check": "CHECK ck_chat_timeline_one_row exists",
}
DATA = {
    "row": "chat_timeline holds exactly one row",
    "since": "no message carries a hidden stamp from before the timeline began",
    "hid": "only a message in a group's gathering was ever hidden as it was sent",
    "again": "only a group's gathering was ever shown again",
}
NEW_LINES = len(SHAPE) + len(DATA)


# --- the family --------------------------------------------------------------------


@dataclass
class Family:
    """The group: its ADMIN, who also keeps it, a co-admin and a MEMBER who
    hosts, with a co-host, someone INVITED, someone who only sees photos
    (SHARER) and someone EXCLUDED. `open` leaves nobody out; `secret` leaves
    the EXCLUDED out."""

    group: str
    container: str
    admin: dict
    host: dict
    co_host: dict
    invited: dict
    sharer: dict
    excluded: dict
    stranger: dict
    places: dict  # name -> membership id
    open: str = ""
    secret: str = ""


async def _family(client, capsys, db_session_factory, *, gatherings=("open", "secret")) -> Family:
    cast = await _cast(client, capsys, db_session_factory)
    seats, places = {}, {"admin": cast.admin_membership}
    for name, address in (("co_host", CO_HOST), ("invited", INVITED), ("sharer", SHARER), ("excluded", EXCLUDED)):
        seats[name], places[name], _ = await _extra_member(client, capsys, db_session_factory, cast, address)
    async with db_session_factory() as db:  # everyone has been here for two months
        await db.execute(
            text("UPDATE memberships SET created_at = now() - interval '60 days' WHERE group_id = :g"),
            {"g": UUID(cast.group_id)},
        )
        await db.commit()
    family = Family(
        group=cast.group_id,
        container=await _container(db_session_factory, cast.group_id),
        admin=cast.admin,
        host=cast.member,
        stranger=cast.stranger,
        places=places,
        **seats,
    )
    if "open" in gatherings:
        family.open = await _gather(client, db_session_factory, family, "Christmas Eve", also=("admin",))
    if "secret" in gatherings:
        family.secret = await _gather(client, db_session_factory, family, "Dad's 60th", left_out=("excluded", "admin"))
    return family


async def _gather(client, db_session_factory, family: Family, title: str, *, also=(), left_out=()) -> str:
    """The MEMBER's gathering: the co-host and INVITED invited, whoever is
    named left out, the rest seeing its photos."""
    made = await _create_in_group(
        client,
        family.host,
        family.group,
        title=title,
        invited=[family.places[name] for name in ("co_host", "invited", *also)],
        left_out=[family.places[name] for name in left_out],
    )
    handle = await _invitation_id(db_session_factory, made["id"], CO_HOST)
    added = await client.post(f"/gatherings/{made['id']}/co-hosts", json={"invitation_id": handle}, headers=family.host)
    assert added.status_code == 201, added.text
    async with db_session_factory() as db:  # and invited all along, so nobody is newly invited
        await db.execute(
            text("UPDATE gathering_invitations SET created_at = now() - interval '59 days' WHERE gathering_id = :g"),
            {"g": UUID(made["id"])},
        )
        await db.commit()
    return made["id"]


async def _plant(
    db_session_factory, gathering_id: str, address: str, body: str, ago: str, *, hidden: bool | None = False, at=None
) -> str:
    """A message `ago` before now, stamped as the send would have."""
    async with db_session_factory() as db:
        made = await db.scalar(
            text(
                "INSERT INTO posts (gathering_id, author_person_id, kind, body, publication_state, hidden_when_sent, created_at) "
                "SELECT :g, id, 'message', :b, 'live', :h, coalesce(:at, now() - CAST(:ago AS interval)) FROM people "
                "WHERE email = :e RETURNING id"
            ),
            {"g": UUID(gathering_id), "b": body, "h": hidden, "e": address, "at": at, "ago": timedelta_of(ago)},
        )
        await db.commit()
        return str(made)


def timedelta_of(ago: str) -> timedelta:
    number, unit = ago.split()
    return timedelta(**{unit if unit.endswith("s") else f"{unit}s": float(number)})


async def _stamp(db_session_factory, post_id: str):
    async with db_session_factory() as db:
        return await db.scalar(text("SELECT hidden_when_sent FROM posts WHERE id = :p"), {"p": UUID(post_id)})


async def _react(client, headers, message_id: str, kind: str = "thumbs_up", on: bool = True):
    return await client.put(f"/messages/{message_id}/reactions", json={"kind": kind, "on": on}, headers=headers)


async def _place(client, family: Family, gathering_id: str, name: str, place: str) -> None:
    done = await _put_place(client, family.host, gathering_id, family.places[name], place)
    assert done.status_code == 200, done.text


async def _items(client, headers, group_id: str, **params) -> dict[str, dict]:
    return _by_id(await _answer(await _gread(client, headers, group_id, **params)))


async def _gphotos(client, headers, group_id: str, **params):
    return await client.get(f"/groups/{group_id}/chat/photos", params=params, headers=headers)


async def _xphotos(client, headers, gathering_id: str, **params):
    return await client.get(f"/gatherings/{gathering_id}/chat/photos", params=params, headers=headers)


async def _entries(response) -> list[dict]:
    return (await _answer(response))["entries"]


async def _timeline_from(db_session_factory, ago: str) -> None:
    async with db_session_factory() as db:
        await db.execute(text("UPDATE chat_timeline SET starts_at = now() - CAST(:ago AS interval)"), {"ago": timedelta_of(ago)})
        await db.commit()


@pytest.fixture
async def a_year_of_photos(db_session_factory):
    """The timeline as if it had begun a year ago, and put back after."""
    async with db_session_factory() as db:
        stood = await db.scalar(text("SELECT starts_at FROM chat_timeline"))
    await _timeline_from(db_session_factory, "365 days")
    yield
    async with db_session_factory() as db:
        await db.execute(text("UPDATE chat_timeline SET starts_at = :at"), {"at": stood})
        await db.commit()


# --- who sees one ---------------------------------------------------------------------


async def test_a_gatherings_message_shows_in_the_groups_chat_by_seat(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    first = (await _sent(await _gsend(client, family.admin, family.group, "In the family chat")))["id"]
    pie = (await _sent(await _xsend(client, family.invited, family.open, "I'll bring the pie")))["id"]
    for name in ("host", "co_host", "invited", "admin"):
        answer = await _answer(await _gread(client, getattr(family, name), family.group))
        assert [item["id"] for item in answer["items"]] == [first, pie], name
        item = _by_id(answer)[pie]
        assert item["kind"] == "message" and item["body"] == "I'll bring the pie", name
        assert item["author"] == {"display_name": "ingrid", "is_self": name == "invited"}
        assert item["place"] == {"id": family.open, "name": "Christmas Eve"}
        assert _by_id(answer)[first]["place"] is None
    # Only its photos, or nothing of it, or not invited at all: no message.
    for name in ("sharer", "excluded"):
        assert list(await _items(client, getattr(family, name), family.group)) == [first], name
    # The gathering's own chat holds its own and no other place's.
    own = await _answer(await _xread(client, family.invited, family.open))
    assert [(item["id"], item["place"]) for item in own["items"]] == [(pie, None)]


async def test_someone_from_outside_the_group_a_former_member_and_a_stranger(client, capsys, db_session_factory):
    """An outsider's words show to the members in that gathering; the family's
    never reach them, and the group's chat is the 404 it was."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    await _on(client, family.host, family.open)
    outsider = await _let_in(client, capsys, family.host, family.open, OUTSIDER)
    said = (await _sent(await _xsend(client, outsider, family.open, "Hello from next door")))["id"]
    await _sent(await _gsend(client, family.admin, family.group, "Family only"))
    assert (await _items(client, family.invited, family.group))[said]["author"]["display_name"] == "outsider"
    assert said not in await _items(client, family.sharer, family.group)
    assert "Family only" not in (await _xread(client, outsider, family.open)).text
    assert (await _leave(client, family.invited, family.group)).status_code == 204
    for headers in (outsider, family.invited, family.stranger):
        for asked in ({}, {"open": "true"}, {"at": said}, {"since": "2026-11-21T10:00:00Z"}):
            refused = await _gread(client, headers, family.group, **asked)
            assert (refused.status_code, refused.content) == await _group_404(client, headers)
        refused = await _gphotos(client, headers, family.group)
        assert (refused.status_code, refused.content) == await _group_404(client, headers)


async def _everything_said_to(client, headers, family: Family, cursors: dict, unknown: str) -> dict[str, tuple[int, bytes]]:
    """Every answer that could give the timeline away, to one person."""
    asked = {
        "newest": {},
        "newest, two": {"limit": 2},
        "open": {"open": "true"},
        "back": {"before": cursors["later"]},
        "on": {"after": cursors["earlier"]},
        "check": {"since": cursors["since"]},
        "long check": {"since": "2026-01-01T00:00:00Z"},
        "at": {"at": unknown},
    }
    said = {name: await _gread(client, headers, family.group, **params) for name, params in asked.items()}
    said["photos"] = await _gphotos(client, headers, family.group)
    said["dots"] = await client.get("/chats/new", headers=headers)
    said["mark"] = await _gmark(client, headers, family.group, unknown)
    said["react"] = await _react(client, headers, unknown)
    said["who"] = await client.get(f"/messages/{unknown}/reactions", headers=headers)
    said["remove"] = await _remove_message(client, headers, unknown)
    return {name: (response.status_code, response.content) for name, response in said.items()}


async def test_for_a_left_out_member_every_answer_is_the_one_from_before_the_gathering_existed(
    client, capsys, db_session_factory, monkeypatch, a_year_of_photos
):
    """Byte for byte, and the keeper's too, whose own surprise it is: a
    gathering made, talked in, photographed, reacted to, hidden harder, shown
    a little and hidden again changes nothing they are ever answered — the
    dots, where a chat opens, and since CK-118 how other people's photos are
    grouped, with its messages and photos standing between them."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    chat, api = family.container, _chat_api()
    at = datetime.now(timezone.utc)
    monkeypatch.setattr(api, "_now", lambda: at)
    await _plant(db_session_factory, chat, MEMBER, "Morning all", "3 hours")
    await _plant(db_session_factory, family.open, INVITED, "Pie or cake?", "2 hours")
    read_to = await _plant(db_session_factory, chat, MEMBER, "Snow today", "1 hours")
    await _photo(db_session_factory, family.open, await _person_id(db_session_factory, MEMBER))
    # One person's photos a few minutes apart, a hidden thing to stand between
    # each two of them: six before their reading place, and five new after it.
    member = await _person_id(db_session_factory, MEMBER)
    for minutes in (100, 95, 85, 78, 72, 65, 50, 40, 30, 20, 10):
        await _photo(db_session_factory, family.open, member, created_at=at - timedelta(minutes=minutes))
    for headers in (family.excluded, family.admin):
        await _marked(await _gmark(client, headers, family.group, read_to))
    cursors = {
        "earlier": api._cursor_of(at - timedelta(hours=4), UUID(int=0)),
        "later": api._cursor_of(at - timedelta(minutes=1), UUID(int=0)),
        "since": (at - timedelta(hours=2)).isoformat(),
    }
    watched = {"left out": family.excluded, "the keeper, left out": family.admin}
    nothing = str(uuid4())
    before = {who: await _everything_said_to(client, headers, family, cursors, nothing) for who, headers in watched.items()}
    for said in before.values():  # the plant is real: photos in two runs, and new
        assert [entry["count"] for entry in json.loads(said["photos"][1])["entries"]] == [6, 6]
        assert json.loads(said["open"][1])["new_photos"] is True and json.loads(said["dots"][1])["groups"]

    family.secret = await _gather(client, db_session_factory, family, "Dad's 60th", left_out=("excluded", "admin"))
    secret = await _plant(db_session_factory, family.secret, INVITED, "He suspects nothing", "90 minutes", hidden=True)
    earlier = await _plant(db_session_factory, family.secret, MEMBER, "The hall is booked", "150 minutes", hidden=False)
    gone = await _plant(db_session_factory, family.secret, MEMBER, "Wrong hall", "80 minutes", hidden=True)
    await _sent(await _xsend(client, family.co_host, family.secret, "Balloons ordered"))
    assert (await _react(client, family.host, secret)).status_code == 200
    assert (await _remove_message(client, family.host, gone)).status_code == 204
    for minutes in (97, 75, 45, 15, 0):
        await _photo(
            db_session_factory,
            family.secret,
            await _person_id(db_session_factory, INVITED),
            created_at=at - timedelta(minutes=minutes),
        )
    for minutes in (35, 25):
        await _plant(db_session_factory, family.secret, INVITED, "More plans", f"{minutes} minutes", hidden=True)
    await _place(client, family, family.secret, "sharer", "left_out")
    await _place(client, family, family.secret, "sharer", "invited")
    # The host's own answers did change: the plant is real, and it cuts theirs.
    assert secret in await _items(client, family.host, family.group)
    assert len(await _entries(await _gphotos(client, family.host, family.group))) > 8

    for who, headers in watched.items():
        for unknown in (secret, earlier, gone):
            after = await _everything_said_to(client, headers, family, cursors, unknown)
            for name, answer in after.items():
                assert answer == before[who][name], (who, name)


async def test_a_member_who_only_sees_the_photos_gets_no_message_and_no_link(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    view = (await _answer(await _gread(client, family.sharer, family.group)))["view"]
    for gathering, hidden in ((family.open, False), (family.secret, True)):
        await _plant(db_session_factory, gathering, INVITED, "Not for you", "1 hours", hidden=hidden)
    answer = await _answer(await _gread(client, family.sharer, family.group, open="true"))
    assert answer["items"] == [] and answer["view"] == view
    assert (await _new(client, family.sharer)) == {"groups": [], "gatherings": []}


# --- hidden --------------------------------------------------------------------------


async def test_a_hidden_gatherings_words_writer_and_reactions_are_in_no_answer_for_anyone(
    client, capsys, db_session_factory
):
    family = await _family(client, capsys, db_session_factory)
    first = await _plant(db_session_factory, family.container, MEMBER, "Good morning", "3 hours")
    planned = await _plant(db_session_factory, family.secret, INVITED, "The cake is hidden", "2 hours", hidden=True)
    own = await _plant(db_session_factory, family.secret, CO_HOST, "In my garage", "1 hours", hidden=True)
    for message in (planned, own):
        assert (await _react(client, family.host, message, "celebrate")).status_code == 200
    for name in ("host", "co_host", "invited"):
        headers = getattr(family, name)
        await _marked(await _gmark(client, headers, family.group, first))
        answers = [
            await _gread(client, headers, family.group, **asked)
            for asked in (
                {},
                {"open": "true"},
                {"at": planned},
                {"since": "2026-01-01T00:00:00Z"},
                {"before": _chat_api()._cursor_of(datetime.now(timezone.utc), UUID(int=0))},
                {"after": _chat_api()._cursor_of(datetime(2026, 1, 1, tzinfo=timezone.utc), UUID(int=0))},
            )
        ]
        for response in answers:
            items = _by_id(await _answer(response))
            for message, writer in ((planned, "invited"), (own, "co_host")):
                link = items[message]
                assert link == {
                    "id": message,
                    "kind": "link",
                    "created_at": link["created_at"],
                    "author": {"display_name": "", "is_self": False},
                    "body": None,
                    "removed": None,
                    "reactions": [],
                    "place": {"id": family.secret, "name": "Dad's 60th"},
                    "new": name != writer,
                    "hidden_now": True,
                    "may_remove": False,
                }, name
            for word in ("cake", "garage", "ingrid", "cohost", "celebrate"):
                assert word not in response.text, (name, word)
    # In its own chat it is as it always was.
    assert _bodies(await _answer(await _xread(client, family.host, family.secret))) == ["The cake is hidden", "In my garage"]


async def test_a_check_never_says_someone_reacted_to_a_hidden_message(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    old = await _plant(db_session_factory, family.secret, INVITED, "Old plan", "2 days", hidden=True)
    seen = await _plant(db_session_factory, family.open, INVITED, "Old and open", "2 days")
    since = (await _answer(await _gread(client, family.host, family.group)))["as_of"]
    for message in (old, seen):
        assert (await _react(client, family.co_host, message)).status_code == 200
    assert list(await _items(client, family.host, family.group, since=since)) == [seen]


async def test_hiding_a_gathering_turns_its_messages_into_links_and_what_was_said_then_stays_one(
    client, capsys, db_session_factory
):
    """Q2 (a): what was said while it was hidden stays a link after; what was
    said before and after shows in full again."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))

    async def kinds() -> dict[str, str]:
        return {i: item["kind"] for i, item in (await _items(client, family.host, family.group)).items()}

    async def hidden_now(reader: str = "host") -> bool:
        """What the link of the message sent meanwhile says of its gathering now."""
        return (await _items(client, getattr(family, reader), family.group))[during]["hidden_now"]

    async def view() -> str:
        return (await _answer(await _gread(client, family.host, family.group)))["view"]

    before = (await _sent(await _xsend(client, family.host, family.open, "Before")))["id"]
    shown = await view()
    assert await kinds() == {before: "message"}
    await _place(client, family, family.open, "excluded", "left_out")
    hidden = await view()
    during = (await _sent(await _xsend(client, family.host, family.open, "During")))["id"]
    assert await kinds() == {before: "link", during: "link"}
    assert await hidden_now() is True
    assert (await _stamp(db_session_factory, before), await _stamp(db_session_factory, during)) == (False, True)
    for place in ("shared_with", "invited"):
        await _place(client, family, family.open, "excluded", place)
        assert await kinds() == {before: "message", during: "link"}
        # Hidden from nobody now, and the link says so.
        assert await hidden_now() is False
    # The one it was hidden from, invited since, is told the same.
    assert await hidden_now("excluded") is False
    after = (await _sent(await _xsend(client, family.host, family.open, "After")))["id"]
    assert await kinds() == {before: "message", during: "link", after: "message"}
    # Each change was said, by a word that means nothing else.
    assert len({shown, hidden}) == 2 and await view() == shown
    # And the gathering's own chat says how the family's shows it.
    for place, said in (("left_out", "link"), ("shared_with", "full")):
        await _place(client, family, family.open, "excluded", place)
        assert (await _answer(await _xread(client, family.invited, family.open)))["main_chat"] == said


async def test_main_chat_is_said_to_the_groups_members_alone(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    await _on(client, family.host, family.secret)
    outsider = await _let_in(client, capsys, family.host, family.secret, OUTSIDER)
    alone = (await _create_standalone(client, family.host))["id"]
    for headers, gathering, said in (
        (family.invited, family.open, "full"),
        (family.invited, family.secret, "link"),
        (outsider, family.secret, None),
        (family.host, alone, None),
    ):
        answer = await _answer(await _xread(client, headers, gathering))
        assert (answer["main_chat"], answer["view"]) == (said, None)
    assert (await _answer(await _gread(client, family.host, family.group)))["main_chat"] is None


async def test_the_deleted_account_of_the_last_one_left_out_shows_the_gathering_again(
    client, capsys, db_session_factory
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    await _place(client, family, family.open, "excluded", "left_out")
    during = (await _sent(await _xsend(client, family.host, family.open, "During")))["id"]
    assert (await delete_account(client, family.excluded)).status_code == 204
    after = (await _sent(await _xsend(client, family.host, family.open, "After")))["id"]
    items = await _items(client, family.host, family.group)
    assert (items[during]["kind"], items[after]["kind"]) == ("link", "message")
    async with db_session_factory() as db:
        assert await db.scalar(text("SELECT shown_again_at FROM gatherings WHERE id = :g"), {"g": UUID(family.open)})


async def test_someone_left_out_who_has_left_the_group_still_hides_it(client, capsys, db_session_factory):
    """They may come back: while their row stands, it stays a link."""
    family = await _family(client, capsys, db_session_factory)
    assert (await _leave(client, family.excluded, family.group)).status_code == 204
    said = (await _sent(await _xsend(client, family.host, family.secret, "Still a secret")))["id"]
    assert (await _items(client, family.invited, family.group))[said]["kind"] == "link"


# --- the stamp, and a send at the same moment as a change ------------------------------------


async def test_every_message_is_stamped_and_no_line_is(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    alone = (await _create_standalone(client, family.host))["id"]
    sent = {
        "group": (await _sent(await _gsend(client, family.host, family.group, "A")))["id"],
        "open": (await _sent(await _xsend(client, family.host, family.open, "B")))["id"],
        "secret": (await _sent(await _xsend(client, family.host, family.secret, "C")))["id"],
        "alone": (await _sent(await _xsend(client, family.host, alone, "D")))["id"],
    }
    stamps = {name: await _stamp(db_session_factory, message) for name, message in sent.items()}
    assert stamps == {"group": False, "open": False, "secret": True, "alone": False}
    await _on(client, family.host, family.open)
    async with db_session_factory() as db:
        assert (await db.execute(text("SELECT DISTINCT hidden_when_sent FROM posts WHERE kind <> 'message'"))).all() == [(None,)]
        with pytest.raises(IntegrityError, match="ck_posts_hidden_stamp_on_a_message"):
            await db.execute(text("UPDATE posts SET hidden_when_sent = false WHERE kind <> 'message'"))


async def test_a_message_from_before_the_timeline_stays_in_its_gatherings_chat(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    old = await _plant(db_session_factory, family.open, INVITED, "From before", "1 hours", hidden=None)
    assert await _items(client, family.host, family.group) == {}
    assert (await _new(client, family.host)) == {"groups": [], "gatherings": [family.open]}
    assert _bodies(await _answer(await _xread(client, family.host, family.open))) == ["From before"]
    since = (await _answer(await _gread(client, family.host, family.group)))["as_of"]
    assert (await _remove_message(client, family.host, old)).status_code == 204
    assert (await _answer(await _gread(client, family.host, family.group, since=since)))["removed"] == []


@pytest.mark.parametrize("hiding", [True, False])
async def test_a_send_that_waits_for_a_change_is_stamped_with_what_the_change_made_so(
    client, capsys, db_session_factory, hiding
):
    """The change first: it holds the gathering, uncommitted, as the send
    arrives; the send waits, and its stamp is the change's."""
    family = await _family(client, capsys, db_session_factory)
    gathering = family.open if hiding else family.secret
    async with db_session_factory() as change:
        await change.execute(text("SELECT id FROM gatherings WHERE id = :g FOR UPDATE"), {"g": UUID(gathering)})
        if hiding:
            await change.execute(
                text("UPDATE gathering_member_places SET place = 'left_out' WHERE gathering_id = :g"), {"g": UUID(gathering)}
            )
        else:
            await change.execute(text("DELETE FROM gathering_member_places WHERE gathering_id = :g"), {"g": UUID(gathering)})
        route = asyncio.create_task(_xsend(client, family.host, gathering, "At that moment"))
        try:
            seen = await _until_the_route_waits_or_finishes(db_session_factory, route)
        finally:
            await change.commit()
        item = await _sent(await route)
    assert await _stamp(db_session_factory, item["id"]) is hiding
    assert seen == "waiting"
    kind = (await _items(client, family.host, family.group))[item["id"]]["kind"]
    assert kind == ("link" if hiding else "message")


async def test_a_change_that_waits_for_a_send_leaves_its_stamp_and_hides_it_at_once(
    client, capsys, db_session_factory, monkeypatch
):
    """The send first: the message is in, uncommitted, as someone is left
    out; the change waits for it, and it is a link the moment both are done."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    waiting: dict = {}

    async def leave_them_out() -> None:
        waiting["change"] = asyncio.create_task(
            _put_place(client, family.host, family.open, family.places["excluded"], "left_out")
        )
        waiting["seen"] = await _until_the_route_waits_or_finishes(db_session_factory, waiting["change"])

    state = _stage(
        monkeypatch,
        when=lambda statement: isinstance(statement, Insert) and statement.table.name == "posts",
        competitor=leave_them_out,
    )
    item = await _sent(await _xsend(client, family.host, family.open, "Just before"))
    assert state["fired"] and (await waiting["change"]).status_code == 200
    assert waiting["seen"] == "waiting"
    assert await _stamp(db_session_factory, item["id"]) is False
    assert (await _items(client, family.host, family.group))[item["id"]]["kind"] == "link"


# --- the door and the window, asked at every read -----------------------------------------------


async def test_a_place_changed_each_way_changes_the_groups_chat_at_once(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    said = await _plant(db_session_factory, family.open, MEMBER, "Bring chairs", "1 hours")

    async def seen() -> tuple[bool, str]:
        answer = await _answer(await _gread(client, family.sharer, family.group))
        return said in _by_id(answer), answer["view"]

    looks = [await seen()]
    for place in ("invited", "shared_with", "left_out", "invited", "left_out", "shared_with"):
        await _place(client, family, family.open, "sharer", place)
        looks.append(await seen())
    assert [shown for shown, _ in looks] == [False, True, False, False, True, False, False]
    without = {view for shown, view in looks if not shown}
    assert len(without) == 1 and without.isdisjoint({view for shown, view in looks if shown})


async def test_turning_outside_invitations_off_takes_their_reading_and_leaves_their_words(
    client, capsys, db_session_factory
):
    """Someone from outside who then joined the family reads both chats; one
    still outside loses the gathering, and what they wrote stands."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    await _on(client, family.host, family.open)
    outsider = await _let_in(client, capsys, family.host, family.open, OUTSIDER)
    said = (await _sent(await _xsend(client, outsider, family.open, "Thank you for having me")))["id"]
    await _off(client, family.host, family.open)
    assert (await _xread(client, outsider, family.open)).status_code == 404
    assert (await _items(client, family.host, family.group))[said]["body"] == "Thank you for having me"


async def test_the_window_is_the_groups_whatever_the_gathering_would_show(client, capsys, db_session_factory):
    """Someone who joined later reads the gathering's chat whole, and in the
    group's nothing from before they joined, until its past is opened."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    old = await _plant(db_session_factory, family.open, MEMBER, "Before they came", "5 days")
    older_link = await _plant(db_session_factory, family.open, MEMBER, "And a secret", "4 days", hidden=True)
    joiner = await _invite_into_group(client, capsys, family.admin, family.group, JOINER)
    membership = [m for m in (await client.get(f"/groups/{family.group}/members", headers=family.admin)).json()["members"] if m["display_name"] == "joiner"]
    family.places["joiner"] = membership[0]["membership_id"]
    await _place(client, family, family.open, "joiner", "invited")
    new = (await _sent(await _xsend(client, family.host, family.open, "Welcome")))["id"]

    async def places() -> list[str]:
        return [i for i, item in (await _items(client, joiner, family.group)).items() if item["place"]]

    assert _bodies(await _answer(await _xread(client, joiner, family.open))) == ["Before they came", "And a secret", "Welcome"]
    assert await places() == [new]
    for refused in (old, older_link):
        assert (await _gmark(client, joiner, family.group, refused)).status_code == 404
    await _set_history(client, family.admin, family.group, True)
    assert await places() == [old, older_link, new]
    await _set_history(client, family.admin, family.group, False)
    assert await places() == [new]


async def test_leaving_and_coming_back_is_a_new_window(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    old = await _plant(db_session_factory, family.open, MEMBER, "While they were here", "1 hours")
    assert old in await _items(client, family.invited, family.group)
    assert (await _leave(client, family.invited, family.group)).status_code == 204
    assert (await _gread(client, family.invited, family.group)).status_code == 404
    # The invitation stands, so the gathering's own chat does too.
    assert _bodies(await _answer(await _xread(client, family.invited, family.open))) == ["While they were here"]
    await _invite_and_accept(client, capsys, family.admin, family.group, INVITED, family.invited)
    back = (await _sent(await _xsend(client, family.host, family.open, "Welcome back")))["id"]
    assert [i for i, item in (await _items(client, family.invited, family.group)).items() if item["place"]] == [back]


# --- one row, two places ---------------------------------------------------------------------------


async def test_a_message_deleted_or_removed_in_one_place_has_left_the_other(client, capsys, db_session_factory):
    """By its writer, by the host and by a co-host; the check in each chat
    says so; held, it is in its own chat alone, for the host too."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    for who, writer in (("invited", INVITED), ("host", INVITED), ("co_host", MEMBER)):
        message = await _plant(db_session_factory, family.open, writer, f"Out by the {who}", "2 days")
        since = (await _answer(await _gread(client, family.host, family.group)))["as_of"]
        headers = getattr(family, who)
        assert (await _items(client, headers, family.group))[message]["may_remove"] is True
        assert (await _remove_message(client, headers, message)).status_code == 204
        for reader in (family.host, family.co_host, family.invited, family.admin):
            assert message not in await _items(client, reader, family.group)
            checked = await _answer(await _gread(client, reader, family.group, since=since))
            assert message in checked["removed"] and message not in _by_id(checked)
        held = _by_id(await _answer(await _xread(client, family.host, family.open)))[message]
        assert held["removed"] is not None and held["may_remove"] is False
        assert message not in _by_id(await _answer(await _xread(client, family.invited, family.open)))
        assert message not in (await _gread(client, family.sharer, family.group, since=since)).text


async def test_the_groups_admin_removes_what_is_the_groups_and_nothing_of_a_gatherings(
    client, capsys, db_session_factory
):
    """Invited to it, and not its host: Remove is refused, and said so on the
    item, in the chat they run."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    in_group = (await _sent(await _gsend(client, family.invited, family.group, "In the family chat")))["id"]
    in_gathering = (await _sent(await _xsend(client, family.invited, family.open, "At the gathering")))["id"]
    own = (await _sent(await _xsend(client, family.admin, family.open, "My own words")))["id"]
    answer = await _answer(await _gread(client, family.admin, family.group))
    assert answer["may_moderate"] is True
    assert {i: item["may_remove"] for i, item in _by_id(answer).items()} == {in_group: True, in_gathering: False, own: True}
    refused = await _remove_message(client, family.admin, in_gathering)
    assert (refused.status_code, refused.content) == await _missing_message(client, family.admin)
    # And the other way about: the host runs the gathering and not the group.
    host_sees = await _items(client, family.host, family.group)
    assert {i: host_sees[i]["may_remove"] for i in (in_group, in_gathering)} == {in_group: False, in_gathering: True}
    assert (await _remove_message(client, family.host, in_group)).status_code == 404
    assert (await _remove_message(client, family.admin, in_group)).status_code == 204


async def test_a_reaction_is_the_messages_wherever_it_was_left(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    message = await _plant(db_session_factory, family.open, INVITED, "I'll bring the pie", "2 days")
    since = (await _answer(await _gread(client, family.host, family.group)))["as_of"]
    assert (await _react(client, family.admin, message, "heart")).status_code == 200
    for headers, mine in ((family.admin, True), (family.host, False)):
        expected = [{"kind": "heart", "count": 1, "mine": mine}]
        assert (await _items(client, headers, family.group))[message]["reactions"] == expected
        assert (await _items(client, headers, family.group, since=since))[message]["reactions"] == expected
        assert _by_id(await _answer(await _xread(client, headers, family.open)))[message]["reactions"] == expected
    # Not from someone who can't read the gathering's chat, though they are in the group.
    refused = await _react(client, family.sharer, message, "heart")
    assert (refused.status_code, refused.content) == await _missing_message(client, family.sharer)


async def test_lines_typing_and_a_send_stay_in_their_own_chat(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    await _invite_into_group(client, capsys, family.admin, family.group, JOINER)
    await _on(client, family.host, family.open)
    since = (await _answer(await _gread(client, family.host, family.group)))["as_of"]
    typing = {"X-Chat-Since": since, "X-Chat-Typing": "1"}
    await _answer(await client.get(f"/gatherings/{family.open}/chat", headers={**family.invited, **typing}))
    in_group = await _answer(await _gread(client, family.host, family.group, since=since))
    in_gathering = await _answer(await _xread(client, family.host, family.open, since=since))
    assert (in_group["typing"], in_gathering["typing"]) == ([], ["ingrid"])
    assert _kinds(in_group) == ["joined"] and _kinds(in_gathering) == ["outside_invitations_on"]
    await _sent(await _gsend(client, family.host, family.group, "To the family"))
    assert _bodies(await _answer(await _xread(client, family.host, family.open))) == []


# --- read once, read everywhere -----------------------------------------------------------------------


async def test_read_in_the_groups_chat_is_read_in_the_gatherings_and_the_other_way(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    first = await _plant(db_session_factory, family.open, INVITED, "One", "3 hours")
    second = await _plant(db_session_factory, family.open, INVITED, "Two", "2 hours")
    both = {"groups": [family.group], "gatherings": [family.open]}
    neither = {"groups": [], "gatherings": []}
    # In the group's chat, by the host.
    assert await _new(client, family.host) == both
    await _marked(await _gmark(client, family.host, family.group, first))
    assert await _new(client, family.host) == both  # the second is still past both
    await _marked(await _gmark(client, family.host, family.group, second))
    assert await _new(client, family.host) == neither
    # In the gathering's, by the co-host.
    assert await _new(client, family.co_host) == both
    await _marked(await _xmark(client, family.co_host, family.open, second))
    assert await _new(client, family.co_host) == neither
    # Something newer lights both again, for each of them.
    await _sent(await _xsend(client, family.invited, family.open, "Three"))
    for headers in (family.host, family.co_host):
        assert await _new(client, headers) == both
    assert await _new(client, family.invited) == neither  # their own words


async def test_the_first_unread_the_count_and_the_landing_agree_with_the_dot(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    ids = {}
    for name, place, address, ago, hidden in (
        ("start", family.container, MEMBER, "9 hours", False),
        ("read there", family.open, INVITED, "8 hours", False),
        ("family", family.container, MEMBER, "7 hours", False),
        ("secret", family.secret, INVITED, "6 hours", True),
        ("open", family.open, INVITED, "5 hours", False),
        ("own", family.open, CO_HOST, "4 hours", False),
    ):
        ids[name] = await _plant(db_session_factory, place, address, name, ago, hidden=hidden)
    await _marked(await _gmark(client, family.co_host, family.group, ids["start"]))
    await _marked(await _xmark(client, family.co_host, family.open, ids["read there"]))
    opened = await _answer(await _gread(client, family.co_host, family.group, open="true"))
    # Not what was read in the gathering, not the link, not their own.
    assert (opened["first_unread"], opened["unread"]) == (ids["family"], 2)
    assert [item["id"] for item in opened["items"]] == list(ids.values())
    at_gathering = await _answer(await _xread(client, family.co_host, family.open, open="true"))
    assert (at_gathering["first_unread"], at_gathering["unread"]) == (ids["open"], 1)
    # Read on in the group's: nothing left in the open gathering's, and the hidden one's stands.
    await _marked(await _gmark(client, family.co_host, family.group, ids["own"]))
    at_gathering = await _answer(await _xread(client, family.co_host, family.open, open="true"))
    assert (at_gathering["first_unread"], at_gathering["unread"]) == (None, 0)
    assert await _new(client, family.co_host) == {"groups": [], "gatherings": [family.secret]}


async def test_a_link_never_clears_the_gathering_and_never_lights_the_groups_chat(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    link = await _plant(db_session_factory, family.secret, INVITED, "Shh", "1 hours", hidden=True)
    only_there = {"groups": [], "gatherings": [family.secret]}
    assert await _new(client, family.host) == only_there
    await _marked(await _gmark(client, family.host, family.group, link))  # shown there, so a place like any other
    assert await _new(client, family.host) == only_there
    assert (await _items(client, family.host, family.group))[link]["new"] is True
    await _marked(await _xmark(client, family.host, family.secret, link))
    assert await _new(client, family.host) == {"groups": [], "gatherings": []}
    assert (await _items(client, family.host, family.group))[link]["new"] is False


async def test_someone_invited_later_has_not_read_what_the_groups_chat_never_showed_them(
    client, capsys, db_session_factory
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    said = await _plant(db_session_factory, family.open, MEMBER, "The address is on the fridge", "2 hours")
    passed = await _plant(db_session_factory, family.container, MEMBER, "Good night", "1 hours")
    await _marked(await _gmark(client, family.sharer, family.group, passed))
    await _place(client, family, family.open, "sharer", "invited")
    assert said in await _items(client, family.sharer, family.group)
    assert await _new(client, family.sharer) == {"groups": [], "gatherings": [family.open]}


async def test_what_was_a_link_as_it_was_passed_is_still_new_once_it_shows(client, capsys, db_session_factory):
    """Sent before the gathering was hidden, passed as a link, and then shown
    again: nobody has read it in the group's chat."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    said = await _plant(db_session_factory, family.open, INVITED, "I can drive", "1 hours")
    await _place(client, family, family.open, "excluded", "left_out")
    await _marked(await _gmark(client, family.host, family.group, said))
    await _place(client, family, family.open, "excluded", "shared_with")
    assert (await _items(client, family.host, family.group))[said]["kind"] == "message"
    assert await _new(client, family.host) == {"groups": [], "gatherings": [family.open]}
    # What comes after is read once for both, as ever.
    later = (await _sent(await _xsend(client, family.invited, family.open, "From noon")))["id"]
    await _marked(await _gmark(client, family.host, family.group, later))
    opened = await _answer(await _xread(client, family.host, family.open))
    assert _bodies(opened) == ["I can drive", "From noon"]
    await _marked(await _xmark(client, family.host, family.open, said))
    assert await _new(client, family.host) == {"groups": [], "gatherings": []}


# --- the page, the check and the open agree --------------------------------------------------------------


@pytest.mark.parametrize("limit", [1, 2, 3, 5])
async def test_equal_instants_across_places_page_with_no_repeat_and_no_miss(client, capsys, db_session_factory, limit):
    family = await _family(client, capsys, db_session_factory)
    at = datetime.now(timezone.utc) - timedelta(hours=1)
    planted = []
    for n in range(3):
        for place in (family.container, family.open, family.secret):
            planted.append(
                await _plant(db_session_factory, place, INVITED, f"{n}", "0 hours", at=at + timedelta(seconds=n // 2), hidden=place == family.secret)
            )
    order = [i["id"] for i in (await _answer(await _gread(client, family.host, family.group)))["items"]]
    assert sorted(order) == sorted(planted)
    checked = await _answer(await _gread(client, family.host, family.group, since=at.isoformat()))
    assert [i["id"] for i in checked["items"]] == order
    await _marked(await _gmark(client, family.host, family.group, order[0]))
    opened = await _answer(await _gread(client, family.host, family.group, open="true"))
    assert [i["id"] for i in opened["items"]] == order

    back, answer = [], await _answer(await _gread(client, family.host, family.group, limit=limit))
    while True:
        back = [i["id"] for i in answer["items"]] + back
        if answer["older"] is None:
            break
        answer = await _answer(await _gread(client, family.host, family.group, limit=limit, before=answer["older"]))
    on, cursor = [], _chat_api()._cursor_of(at - timedelta(seconds=1), UUID(int=0))
    while cursor is not None:
        answer = await _answer(await _gread(client, family.host, family.group, limit=limit, after=cursor))
        on, cursor = on + [i["id"] for i in answer["items"]], answer["newer"]
    assert back == on == order


async def test_a_chat_is_read_at_one_message(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    ids = [await _plant(db_session_factory, family.open, INVITED, f"{n}", f"{40 - n} hours") for n in range(40)]
    answer = await _answer(await _xread(client, family.host, family.open, at=ids[25], limit=30))
    assert answer["at"] == ids[25] and [i["id"] for i in answer["items"]] == ids[5:35]
    assert answer["older"] is not None and answer["newer"] is not None and answer["first_unread"] is None
    # With a reading place, what is unread is said too: on the page, or not at all.
    await _marked(await _xmark(client, family.host, family.open, ids[23]))
    answer = await _answer(await _xread(client, family.host, family.open, at=ids[25], limit=30))
    assert (answer["at"], answer["first_unread"], answer["unread"]) == (ids[25], ids[24], 16)
    await _marked(await _xmark(client, family.co_host, family.open, ids[0]))
    answer = await _answer(await _xread(client, family.co_host, family.open, at=ids[30], limit=30))
    assert (answer["at"], answer["first_unread"], answer["unread"]) == (ids[30], None, 39)
    # One that isn't shown here is as if none had been asked for.
    opened = await _answer(await _xread(client, family.host, family.open, open="true"))
    for unknown in (str(uuid4()), await _plant(db_session_factory, family.container, MEMBER, "Elsewhere", "1 hours")):
        answer = await _answer(await _xread(client, family.host, family.open, at=unknown))
        assert {**answer, "as_of": None} == {**opened, "as_of": None}
    for params in ({"at": "yesterday"}, {"at": ids[0], "open": "true"}, {"at": ids[0], "since": "2026-11-21T10:00:00Z"}):
        assert (await _xread(client, family.host, family.open, **params)).status_code == 422, params


# --- photos ------------------------------------------------------------------------------------------------


async def test_photos_stand_beside_the_messages_by_seat(client, capsys, db_session_factory, a_year_of_photos):
    family = await _family(client, capsys, db_session_factory)
    host, invited = await _person_id(db_session_factory, MEMBER), await _person_id(db_session_factory, INVITED)
    noon = datetime.now(timezone.utc) - timedelta(days=2)
    shown = [
        await _photo(db_session_factory, family.open, invited, created_at=noon + timedelta(minutes=n), caption=f"No {n}")
        for n in range(6)
    ]
    secret = await _photo(db_session_factory, family.secret, host, created_at=noon + timedelta(hours=5), caption="The cake")
    for name in ("host", "co_host", "invited"):
        entry, link = await _entries(await _gphotos(client, getattr(family, name), family.group))
        assert {k: entry[k] for k in ("id", "kind", "place", "opens_chat", "author", "count", "photo_ids")} == {
            "id": shown[0],
            "kind": "photos",
            "place": {"id": family.open, "name": "Christmas Eve"},
            "opens_chat": True,
            "author": {"display_name": "ingrid", "is_self": name == "invited"},
            "count": 6,
            "photo_ids": shown,
        }
        assert datetime.fromisoformat(entry["at"]) == noon
        assert [photo["id"] for photo in entry["photos"]] == shown[:4]
        listed = {item["id"]: item for item in (await client.get(f"/gatherings/{family.open}/media", headers=getattr(family, name))).json()["media"]}
        assert entry["photos"] == [listed[photo["id"]] for photo in entry["photos"]]
        # A hidden gathering's are a link: where and when, and nothing else.
        assert set(link) == {"id", "kind", "at", "place", "new"} and link["kind"] == "photos_link"
        assert link["place"] == {"id": family.secret, "name": "Dad's 60th"}
        assert secret not in json.dumps(link) and "cake" not in json.dumps(link)
    # Whoever sees only its photos: the open one's, no way into its chat, and
    # nothing of the hidden one — left out of it, or only seeing its photos.
    for headers in (family.sharer, family.excluded):
        (entry,) = await _entries(await _gphotos(client, headers, family.group))
        assert (entry["id"], entry["opens_chat"]) == (shown[0], False)
    # In the gathering's own chat, its own, in full, hidden or not.
    (own,) = await _entries(await _xphotos(client, family.invited, family.secret))
    assert (own["kind"], own["place"], own["photo_ids"]) == ("photos", None, [secret])
    for headers in (family.sharer, family.excluded, family.stranger):
        for gathering in (family.open, family.secret):
            assert (await _xphotos(client, headers, gathering)).status_code == 404
    text_ = (await _gphotos(client, family.host, family.group)).text
    assert "http" not in text_ and "X-Amz" not in text_


async def test_a_member_with_no_place_on_a_gathering_is_told_nothing_of_its_photos(
    client, capsys, db_session_factory, a_year_of_photos
):
    """Someone who joined after it was over holds no row on it, so it is
    hidden from nobody and still not theirs: no entry, no link, and the same
    word as before a photo was added (`_visible_media`, the one audience)."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    async with db_session_factory() as db:
        await db.execute(
            text("DELETE FROM gathering_member_places WHERE gathering_id = :g AND person_id = (SELECT id FROM people WHERE email = :e)"),
            {"g": UUID(family.open), "e": SHARER},
        )
        await db.commit()
    before = await _answer(await _gphotos(client, family.sharer, family.group))
    assert before["entries"] == []
    await _photo(db_session_factory, family.open, await _person_id(db_session_factory, MEMBER))
    assert await _answer(await _gphotos(client, family.sharer, family.group)) == before
    assert (await _answer(await _gread(client, family.sharer, family.group)))["photos"] == before["photos"]
    # And theirs to see for someone it was shared with.
    assert len(await _entries(await _gphotos(client, family.invited, family.group))) == 1


async def test_a_run_is_one_person_one_place_no_gap_over_an_hour_and_nothing_between(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    other = await _gather(client, db_session_factory, family, "Easter", also=("admin",))
    host, invited = await _person_id(db_session_factory, MEMBER), await _person_id(db_session_factory, INVITED)
    noon = datetime.now(timezone.utc) - timedelta(days=3)

    async def add(minutes: int, who=host, gathering=family.open) -> str:
        return await _photo(db_session_factory, gathering, who, created_at=noon + timedelta(minutes=minutes))

    # 59, then 60, and then 61 minutes after the one before.
    runs = [[await add(0), await add(59), await add(119)], [await add(180)]]
    entries = await _entries(await _gphotos(client, family.admin, family.group))
    assert [entry["photo_ids"] for entry in entries] == runs
    # Someone else's photo between two of them ends the run, and so does the
    # same person's in another place (CK-118): four that were two.
    theirs = [await add(130, invited)]
    elsewhere = [await add(140, gathering=other)]
    runs.insert(1, [await add(150)])
    entries = await _entries(await _gphotos(client, family.admin, family.group))
    assert [entry["photo_ids"] for entry in entries] == [runs[0], theirs, elsewhere, runs[1] + runs[2]]
    runs = [runs[0], runs[1] + runs[2]]
    # A range takes the entries that stand in it, and never cuts a run.
    stands = {name: (noon + timedelta(minutes=m)).isoformat() for name, m in (("noon", 0), ("inside", 10), ("half", 130), ("last", 150))}
    for span, expected in (
        ({"from": stands["noon"], "to": stands["noon"]}, [runs[0]]),
        ({"from": stands["inside"]}, [theirs, elsewhere, runs[1]]),
        ({"to": stands["half"]}, [runs[0], theirs]),
        ({"from": stands["last"]}, [runs[1]]),
    ):
        entries = await _entries(await _gphotos(client, family.admin, family.group, **span))
        assert [entry["photo_ids"] for entry in entries] == expected, span
    for bad in ({"from": "2026-11-21T10:00:00"}, {"to": "yesterday"}, {"from": "0001-01-01T00:00:00Z"}):
        assert (await _gphotos(client, family.admin, family.group, **bad)).status_code == 422


async def test_a_photo_waiting_binned_failed_or_from_before_is_in_no_run_and_one_put_back_is(
    client, capsys, db_session_factory
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    host = await _person_id(db_session_factory, MEMBER)

    async def look() -> tuple[list, str]:
        answer = await _answer(await _gphotos(client, family.host, family.group))
        said = (await _answer(await _gread(client, family.host, family.group)))["photos"]
        assert said == answer["photos"]
        return [entry["photo_ids"] for entry in answer["entries"]], said

    nothing = await look()
    assert nothing[0] == []
    for how in (
        {"publication_state": PublicationState.PENDING},
        {"publication_state": PublicationState.REMOVED, "removed_by_person_id": host},
        {"status": MediaStatus.FAILED, "publication_state": PublicationState.PENDING, "failure_reason": MediaFailureReason.UNREADABLE},
        {"status": MediaStatus.UPLOADED, "publication_state": PublicationState.PENDING},
        {"created_at": datetime.now(timezone.utc) - timedelta(days=30)},  # before the timeline
    ):
        await _photo(db_session_factory, family.open, host, **how)
        assert await look() == nothing, how
    one = await _photo(db_session_factory, family.open, host)
    two = await _photo(db_session_factory, family.open, host)
    there = await look()
    assert there[0] == [[one, two]] and there[1] != nothing[1]
    assert (await client.post(f"/media/{one}/remove", headers=family.host)).status_code == 200
    binned = await look()
    assert binned[0] == [[two]] and binned[1] not in (there[1], nothing[1])
    assert (await client.post(f"/media/{one}/restore", headers=family.host)).status_code == 200
    assert await look() == there


async def test_photos_keep_the_window_and_a_standalone_gathering_has_them_too(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    host = await _person_id(db_session_factory, MEMBER)
    old = await _photo(db_session_factory, family.open, host, created_at=datetime.now(timezone.utc) - timedelta(days=90))
    assert await _entries(await _gphotos(client, family.invited, family.group)) == []
    await _set_history(client, family.admin, family.group, True)
    (entry,) = await _entries(await _gphotos(client, family.invited, family.group))
    assert entry["photo_ids"] == [old]
    alone = (await _create_standalone(client, family.host))["id"]
    mine = await _photo(db_session_factory, alone, host)
    (entry,) = await _entries(await _xphotos(client, family.host, alone))
    assert (entry["photo_ids"], entry["place"]) == ([mine], None)


# --- nothing logged; the migration; the verifier ------------------------------------------------------------


async def test_nothing_of_it_is_logged(client, capsys, db_session_factory, caplog):
    family = await _family(client, capsys, db_session_factory)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        await _sent(await _xsend(client, family.host, family.secret, "zucchini"))
        await _answer(await _gread(client, family.host, family.group))
        await _answer(await _gphotos(client, family.host, family.group))
        await _place(client, family, family.secret, "excluded", "invited")
    assert [record for record in caplog.records if record.name.startswith("covey-keep")] == []
    assert "zucchini" not in caplog.text and "60th" not in caplog.text


async def _shape(db_session_factory) -> dict:
    async with db_session_factory() as db:

        async def column(sql: str) -> set:
            return set((await db.execute(text(sql))).scalars())

        return {
            "head": await column("SELECT version_num FROM alembic_version"),
            "columns": await column(
                "SELECT table_name || '.' || column_name || ' ' || is_nullable || ' ' || data_type "
                "FROM information_schema.columns WHERE table_name = 'chat_timeline' "
                "OR column_name IN ('hidden_when_sent', 'shown_again_at')"
            ),
            "constraints": await column(
                "SELECT conname FROM pg_constraint WHERE conname LIKE '%hidden_stamp%' OR conname LIKE '%chat_timeline%'"
            ),
        }


async def test_0046_round_trip_keeps_every_message_and_begins_again(client, capsys, db_session_factory, at_head_afterwards):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    said = (await _sent(await _xsend(client, family.host, family.open, "Kept through")))["id"]
    head = await _shape(db_session_factory)
    assert head == {
        "head": {"0048"},
        "columns": {
            "posts.hidden_when_sent YES boolean",
            "gatherings.shown_again_at YES timestamp with time zone",
            "chat_timeline.id NO smallint",
            "chat_timeline.starts_at NO timestamp with time zone",
        },
        "constraints": {"ck_posts_hidden_stamp_on_a_message", "ck_chat_timeline_one_row", "pk_chat_timeline"},
    }
    async with db_session_factory() as db:
        began = await db.scalar(text("SELECT starts_at FROM chat_timeline"))
    await _migrate("downgrade", "0045", capsys)
    assert await _shape(db_session_factory) == {"head": {"0045"}, "columns": set(), "constraints": set()}
    await _migrate("upgrade", "head", capsys)
    assert await _shape(db_session_factory) == head
    assert await _stamp(db_session_factory, said) is None
    assert await _items(client, family.host, family.group) == {}
    assert _bodies(await _answer(await _xread(client, family.host, family.open))) == ["Kept through"]
    async with db_session_factory() as db:
        assert await db.scalar(text("SELECT starts_at FROM chat_timeline")) > began
    _assert_green()


def test_the_verifier_counts_ten_lines_more():
    assert VERIFIER_TOTAL == 535 + NEW_LINES + 47 + 7 == 599


async def test_the_verifiers_lines_pass_and_each_fails_on_its_plant(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory)
    said = (await _sent(await _xsend(client, family.host, family.open, "One")))["id"]
    await _sent(await _gsend(client, family.host, family.group, "Two"))
    alone = (await _create_standalone(client, family.host))["id"]
    out = _assert_green()
    for label in (*SHAPE.values(), *DATA.values()):
        assert any(row.startswith(f"PASS  {label}") for row in out.splitlines()), label
    async with db_session_factory() as db:
        began = await db.scalar(text("SELECT starts_at FROM chat_timeline"))
    params = {"p": UUID(said), "c": UUID(family.container), "a": UUID(alone), "at": began}

    def renamed(table: str, name: str) -> tuple[str, str]:
        return (
            f"ALTER TABLE {table} RENAME CONSTRAINT {name} TO ck_planted",
            f"ALTER TABLE {table} RENAME CONSTRAINT ck_planted TO {name}",
        )

    plants = [
        (["stamp_check"], *renamed("posts", "ck_posts_hidden_stamp_on_a_message")),
        (["one_check"], *renamed("chat_timeline", "ck_chat_timeline_one_row")),
        (
            ["one_id"],
            "ALTER TABLE chat_timeline DROP CONSTRAINT pk_chat_timeline; ALTER TABLE chat_timeline ALTER COLUMN id DROP NOT NULL",
            "ALTER TABLE chat_timeline ALTER COLUMN id SET NOT NULL; ALTER TABLE chat_timeline ADD CONSTRAINT pk_chat_timeline PRIMARY KEY (id)",
        ),
        (
            ["one_start"],
            "ALTER TABLE chat_timeline ALTER COLUMN starts_at DROP NOT NULL",
            "ALTER TABLE chat_timeline ALTER COLUMN starts_at SET NOT NULL",
        ),
        (["row"], "DELETE FROM chat_timeline", "INSERT INTO chat_timeline (id, starts_at) VALUES (1, :at)"),
        (
            ["since"],
            "UPDATE posts SET created_at = CAST(:at AS timestamptz) - interval '1 second' WHERE id = :p",
            "UPDATE posts SET created_at = now() WHERE id = :p",
        ),
        (
            ["hid"],
            "UPDATE posts SET hidden_when_sent = true WHERE gathering_id = :c AND kind = 'message'",
            "UPDATE posts SET hidden_when_sent = false WHERE gathering_id = :c AND kind = 'message'",
        ),
        (
            ["again"],
            "UPDATE gatherings SET shown_again_at = now() WHERE id = :a",
            "UPDATE gatherings SET shown_again_at = NULL WHERE id = :a",
        ),
    ]
    every = {**SHAPE, **DATA}
    for keys, plant, undo in plants:
        async with _planted_many(db_session_factory, plant, undo, params):
            _assert_red([every[key] for key in keys])
    _assert_green()


async def test_the_verifiers_column_lines_fail_where_a_column_can_not_be_empty(db_session_factory):
    for table, column, key in (("posts", "hidden_when_sent", "stamp"), ("gatherings", "shown_again_at", "shown")):
        async with _planted_many(
            db_session_factory,
            f"ALTER TABLE {table} ALTER COLUMN {column} SET NOT NULL",
            f"ALTER TABLE {table} ALTER COLUMN {column} DROP NOT NULL",
            {},
        ):
            _assert_red([SHAPE[key]])


# --- used by nobody else ---------------------------------------------------------------------------------------


async def test_a_missing_id_is_the_same_404_as_ever(client, capsys, db_session_factory):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    for path in (f"/groups/{MISSING}/chat/photos", f"/gatherings/{MISSING}/chat/photos"):
        assert (await client.get(path)).status_code == 401
        assert (await client.get(path, headers=family.host)).status_code == 404
    await _signed_in_headers(client, capsys, ADMIN)

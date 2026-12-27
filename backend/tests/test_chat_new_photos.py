"""A photo counts as new in the chat (CK-118; decisions/2026-11-21-the-chat-
who-reads-it-and-what-it-keeps.md §8; Steven's decision of 2026-12-26).

- **NEW** as a message is: someone else's, shown to this reader in full in
  this chat, past their reading place by its own `published_at` and id. It
  lights the dots, a chat opens at it, and a mark through it moves the one
  place both kinds share. No number counts it.
- **READ ONCE** for the group's chat and the gathering's, by the messages' own
  rule.
- **A RUN ENDS** where something else the reader is shown stands between its
  photos, so none is ever new and above what was read; and never where what
  stands between is something they are not shown, which would tell them of it.
- **A HIDDEN GATHERING'S** light that gathering alone, and its link says
  whether any is new there.

That a left-out member finds no trace is pinned whole, byte for byte, in
tests/test_chat_timeline.py. The surface is
frontend/src/routes/chat-new-photos.test.tsx.
"""

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import text

from app.models.enums import MediaFailureReason, MediaStatus, PublicationState
from tests.test_chat import (
    JOINER,
    _answer,
    _chat_api,
    _gread,
    _gsend,
    _invite_into_group,
    _remove_message,
    _sent,
    _xread,
    _xsend,
)
from tests.test_chat_history import _set as _set_history
from tests.test_chat_reading import _gmark, _marked, _new, _no_such_message, _positions, _xmark
from tests.test_chat_timeline import (  # noqa: F401 — the fixture
    CO_HOST,
    INVITED,
    OUTSIDER,
    SHARER,
    _entries,
    _family,
    _gphotos,
    _place,
    _plant,
    _xphotos,
    a_year_of_photos,
    timedelta_of,
)
from tests.test_gatherings import _create as _create_standalone
from tests.test_group_media import _photo
from tests.test_group_membership import ADMIN, MEMBER, _person_id
from tests.test_groups import MISSING
from tests.test_outside_invitations import _let_in, _on

NOTHING = {"groups": [], "gatherings": []}


async def _added(db_session_factory, gathering_id: str, address: str, when: str | datetime, **how) -> str:
    """A published photo, `when` before now or at an instant."""
    at = datetime.now(timezone.utc) - timedelta_of(when) if isinstance(when, str) else when
    person = await _person_id(db_session_factory, address)
    return await _photo(db_session_factory, gathering_id, person, created_at=at, **how)


async def _opened(client, headers, group_id: str, **params) -> dict:
    return await _answer(await _gread(client, headers, group_id, open="true", **params))


async def _opened_at(client, headers, group_id: str, message_id: str) -> dict:
    return await _answer(await _gread(client, headers, group_id, at=message_id, limit=30))


async def _xopened(client, headers, gathering_id: str) -> dict:
    return await _answer(await _xread(client, headers, gathering_id, open="true"))


async def _runs(client, headers, group_id: str) -> list:
    """Each entry's photos, or a link's kind."""
    return [entry.get("photo_ids", entry["kind"]) for entry in await _entries(await _gphotos(client, headers, group_id))]


# --- the dots, by seat -----------------------------------------------------------------


async def test_a_photo_alone_lights_each_readers_own_chats_and_never_its_own_uploaders(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory)
    await _on(client, family.host, family.open)
    outsider = await _let_in(client, capsys, family.host, family.open, OUTSIDER)
    everyone = ("host", "co_host", "invited", "admin", "sharer", "excluded", "stranger")
    for name in everyone:
        assert await _new(client, getattr(family, name)) == NOTHING, name
    await _added(db_session_factory, family.open, INVITED, "1 hour")
    both = {"groups": [family.group], "gatherings": [family.open]}
    group_alone = {"groups": [family.group], "gatherings": []}
    expected = {
        "host": both,
        "co_host": both,
        "admin": both,
        "invited": NOTHING,  # their own
        "sharer": group_alone,  # its photos alone: no way into its chat
        "excluded": group_alone,  # shared with on this one
        "stranger": NOTHING,
    }
    for name in everyone:
        assert await _new(client, getattr(family, name)) == expected[name], name
    assert await _new(client, outsider) == {"groups": [], "gatherings": [family.open]}
    # What opening each says agrees with its dot, and the number stays messages alone.
    for name in everyone[:-1]:
        opened = await _opened(client, getattr(family, name), family.group)
        assert opened["new_photos"] is (expected[name] != NOTHING), name
        assert (opened["new_messages"], opened["unread"], opened["first_unread"]) == (False, 0, None), name
        assert opened["newest_photo"]["author"] == {"display_name": "ingrid", "is_self": name == "invited"}
    for headers, new in ((family.host, True), (outsider, True), (family.invited, False)):
        assert (await _xopened(client, headers, family.open))["new_photos"] is new


async def test_a_standalone_gatherings_photo_is_new_in_its_chat(client, capsys, db_session_factory, a_year_of_photos):
    family = await _family(client, capsys, db_session_factory, gatherings=())
    alone = (await _create_standalone(client, family.host))["id"]
    photo = await _photo(db_session_factory, alone, await _person_id(db_session_factory, INVITED))
    assert await _new(client, family.host) == {"groups": [], "gatherings": [alone]}
    await _marked(await _xmark(client, family.host, alone, photo))
    assert await _new(client, family.host) == NOTHING
    opened = await _xopened(client, family.host, alone)
    assert (opened["new_photos"], opened["newest_photo"]["author"]["display_name"]) == (False, "ingrid")


# --- read once, and the one place ------------------------------------------------------


@pytest.mark.parametrize("read_in", ["group", "gathering"])
async def test_a_photo_read_in_one_chat_is_read_in_the_other(
    client, capsys, db_session_factory, a_year_of_photos, read_in
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    before_it = await _plant(db_session_factory, family.open, INVITED, "Before it", "3 hours")
    photo = await _added(db_session_factory, family.open, INVITED, "2 hours")
    lit = {"groups": [family.group], "gatherings": [family.open]}

    async def mark(through: str) -> None:
        if read_in == "group":
            await _marked(await _gmark(client, family.host, family.group, through))
        else:
            await _marked(await _xmark(client, family.host, family.open, through))

    async def new_photos() -> tuple[bool, bool]:
        there, here = await _opened(client, family.host, family.group), await _xopened(client, family.host, family.open)
        return there["new_photos"], here["new_photos"]

    await mark(before_it)  # a message this side of it: read, and the photo still new
    assert await _new(client, family.host) == lit
    assert await new_photos() == (True, True)
    await mark(photo)
    assert await _new(client, family.host) == NOTHING
    assert await new_photos() == (False, False)
    # The place is the photo's own instant and id, in the chat it was read in.
    chat = family.container if read_in == "group" else family.open
    async with db_session_factory() as db:
        published = await db.scalar(text("SELECT published_at FROM media WHERE id = :m"), {"m": UUID(photo)})
    host = await _person_id(db_session_factory, MEMBER)
    assert (await _positions(db_session_factory))[(host, chat)] == (published, photo)
    # A message the other side of it is new; marking that far reads both, and going back moves nothing.
    after_it = await _plant(db_session_factory, family.open, INVITED, "After it", "1 hours")
    assert await _new(client, family.host) == lit
    assert await new_photos() == (False, False)
    await mark(after_it)
    await mark(photo)
    assert await _new(client, family.host) == NOTHING


async def test_a_photo_and_a_message_at_one_instant_stand_by_their_ids(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    at = datetime.now(timezone.utc) - timedelta(hours=1)
    kinds = {}
    for n in range(3):
        kinds[await _plant(db_session_factory, family.container, INVITED, f"No {n}", "0 hours", at=at)] = "message"
        kinds[await _added(db_session_factory, family.open, INVITED, at)] = "photo"
    in_order = sorted(kinds, key=UUID)
    everything = await _opened(client, family.host, family.group)
    assert (everything["new_messages"], everything["new_photos"]) == (True, True)
    for n, through in enumerate(in_order):
        await _marked(await _gmark(client, family.host, family.group, through))
        rest = in_order[n + 1 :]
        left = [kinds[one] for one in rest]
        opened = await _opened(client, family.host, family.group)
        assert opened["first_unread"] == (rest[0] if rest else None)
        assert (opened["unread"], opened["new_photos"]) == (left.count("message"), "photo" in left)
        assert await _new(client, family.host) == {
            "groups": [family.group] if rest else [],
            "gatherings": [family.open] if "photo" in left else [],
        }


async def test_a_mark_through_a_photo_this_chat_does_not_show_is_the_same_404(
    client, capsys, db_session_factory, a_year_of_photos, caplog
):
    family = await _family(client, capsys, db_session_factory)
    alone = (await _create_standalone(client, family.host))["id"]
    host = await _person_id(db_session_factory, MEMBER)
    shown = await _added(db_session_factory, family.open, INVITED, "1 hour")
    hidden = await _added(db_session_factory, family.secret, INVITED, "1 hour")
    waiting = {"publication_state": PublicationState.PENDING}
    refused = {
        "a hidden gathering's": hidden,
        "another gathering's": await _added(db_session_factory, alone, INVITED, "1 hour"),
        "one waiting": await _added(db_session_factory, family.open, INVITED, "1 hour", **waiting),
        "one of the host's own, binned": await _added(
            db_session_factory,
            family.open,
            MEMBER,
            "1 hour",
            publication_state=PublicationState.REMOVED,
            removed_by_person_id=host,
        ),
        "one that failed": await _added(
            db_session_factory,
            family.open,
            MEMBER,
            "1 hour",
            status=MediaStatus.FAILED,
            failure_reason=MediaFailureReason.UNREADABLE,
            **waiting,
        ),
        "one from before the timeline": await _added(db_session_factory, family.open, INVITED, "500 days"),
        "an unknown id": MISSING,
    }
    missing = await _no_such_message(client, family.host, _gmark, family.group)
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        for what, photo in refused.items():
            response = await _gmark(client, family.host, family.group, photo)
            assert (response.status_code, response.content) == missing, what
            response = await _xmark(client, family.host, family.open, photo)
            assert (response.status_code, response.content) == missing, what
        # The left out of the hidden one, and who sees only its photos, learn nothing by trying it.
        for name in ("excluded", "admin", "sharer"):
            response = await _gmark(client, getattr(family, name), family.group, hidden)
            assert (response.status_code, response.content) == missing, name
        assert await _positions(db_session_factory) == {}
        await _marked(await _xmark(client, family.host, family.secret, hidden))
        for name in ("host", "sharer", "invited"):  # whoever's it is, one's own too
            await _marked(await _gmark(client, getattr(family, name), family.group, shown))
    assert [record for record in caplog.records if record.name.startswith("covey-keep")] == []


# --- from when --------------------------------------------------------------------------


async def test_what_is_new_starts_where_they_joined_with_the_past_open_or_closed(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    old = await _added(db_session_factory, family.open, INVITED, "1 hour")
    joiner = await _invite_into_group(client, capsys, family.admin, family.group, JOINER)
    # Given its photos, so nothing but the instant keeps this one from being new.
    async with db_session_factory() as db:
        await db.execute(
            text(
                "INSERT INTO gathering_member_places (gathering_id, person_id, place) "
                "SELECT :g, id, 'shared_with' FROM people WHERE email = :e ON CONFLICT DO NOTHING"
            ),
            {"g": UUID(family.open), "e": JOINER},
        )
        await db.commit()
    assert await _runs(client, joiner, family.group) == []
    assert await _new(client, joiner) == NOTHING
    await _set_history(client, family.admin, family.group, True)
    assert await _runs(client, joiner, family.group) == [[old]]
    assert await _new(client, joiner) == NOTHING
    assert (await _opened(client, joiner, family.group))["new_photos"] is False
    await _marked(await _gmark(client, joiner, family.group, old))  # one they can read now
    await _set_history(client, family.admin, family.group, False)
    newer = await _photo(db_session_factory, family.open, await _person_id(db_session_factory, INVITED))
    assert await _new(client, joiner) == {"groups": [family.group], "gatherings": []}
    opened = await _opened(client, joiner, family.group)
    assert (opened["new_photos"], opened["first_unread"]) == (True, newer)


async def test_someone_invited_later_has_not_read_it_in_the_gatherings_chat(
    client, capsys, db_session_factory, a_year_of_photos
):
    """The rule messages have: they could not have read it there as they
    passed it in the group's chat."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    photo = await _added(db_session_factory, family.open, INVITED, "1 hour")
    await _marked(await _gmark(client, family.sharer, family.group, photo))
    assert await _new(client, family.sharer) == NOTHING
    await _place(client, family, family.open, "sharer", "invited")
    assert await _new(client, family.sharer) == {"groups": [], "gatherings": [family.open]}


# --- a run that grows ---------------------------------------------------------------------


async def test_a_run_grows_where_it_stands_and_is_new_again_until_something_is_said_after_it(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    one = await _added(db_session_factory, family.open, INVITED, "50 minutes")
    two = await _added(db_session_factory, family.open, INVITED, "45 minutes")
    (entry,) = await _entries(await _gphotos(client, family.host, family.group))
    assert entry["id"] == one and entry["through"]["id"] == two and entry["through"]["at"] > entry["at"]
    await _marked(await _gmark(client, family.host, family.group, two))
    # The next with nothing said between: the same row, new again, and the page opens at the new one.
    three = await _added(db_session_factory, family.open, INVITED, "40 minutes")
    (entry,) = await _entries(await _gphotos(client, family.host, family.group))
    assert (entry["id"], entry["photo_ids"], entry["through"]["id"]) == (one, [one, two, three], three)
    opened = await _opened(client, family.host, family.group)
    assert (opened["first_unread"], opened["first_unread_at"]) == (three, entry["through"]["at"])
    # Something said after it, and read: what comes next stands below that.
    said = await _plant(db_session_factory, family.container, ADMIN, "Lovely", "30 minutes")
    await _marked(await _gmark(client, family.host, family.group, said))
    four = await _added(db_session_factory, family.open, INVITED, "20 minutes")
    assert await _runs(client, family.host, family.group) == [[one, two, three], [four]]
    assert (await _opened(client, family.host, family.group))["first_unread"] == four


async def test_a_run_is_cut_by_all_that_its_reader_is_shown_and_by_nothing_else(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory)
    added = [await _added(db_session_factory, family.open, INVITED, f"{58 - n * 10} minutes") for n in range(6)]
    between = [f"{53 - n * 10} minutes" for n in range(5)]
    readers, onlookers = ("host", "co_host", "invited", "admin"), ("sharer", "excluded")

    async def runs(name: str) -> list:
        return await _runs(client, getattr(family, name), family.group)

    for name in readers + onlookers:
        assert await runs(name) == [added], name
    # A message of its own gathering: for whoever reads that chat, and nobody else.
    await _plant(db_session_factory, family.open, MEMBER, "Look at these", between[0])
    for name in readers:
        assert await runs(name) == [added[:1], added[1:]], name
    # A hidden gathering's link and its photos: for whoever reads its chat, never for the ones it is hidden from.
    await _plant(db_session_factory, family.secret, INVITED, "He suspects nothing", between[1], hidden=True)
    await _added(db_session_factory, family.secret, CO_HOST, between[2])
    for name in ("host", "co_host", "invited"):
        assert await runs(name) == [added[:1], added[1:2], added[2:3], "photos_link", added[3:]], name
    assert await runs("admin") == [added[:1], added[1:]]
    for name in onlookers:
        assert await runs(name) == [added], name
    # A message of the group's own, for everyone; held, for the people who run the group alone.
    said = await _plant(db_session_factory, family.container, MEMBER, "Oops", between[3])
    for name in onlookers:
        assert await runs(name) == [added[:4], added[4:]], name
    assert (await _remove_message(client, family.host, said)).status_code == 204
    for name in onlookers:
        assert await runs(name) == [added], name
    assert await runs("admin") == [added[:1], added[1:4], added[4:]]
    # A line the chat wrote itself.
    async with db_session_factory() as db:
        await db.execute(
            text(
                "INSERT INTO posts (gathering_id, author_person_id, kind, publication_state, created_at) "
                "SELECT :g, id, 'joined', 'live', now() - interval '13 minutes' FROM people WHERE email = :e"
            ),
            {"g": UUID(family.container), "e": SHARER},
        )
        await db.commit()
    assert await runs("sharer") == [added[:5], added[5:]]
    # In the gathering's own chat, its own messages and nothing of the group's.
    own = await _entries(await _xphotos(client, family.host, family.open))
    assert [entry["photo_ids"] for entry in own] == [added[:1], added[1:]]


async def test_someone_elses_photos_end_a_run_and_a_range_never_cuts_one(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    added = {
        minutes: await _added(db_session_factory, family.open, who, f"{minutes} minutes")
        for minutes, who in ((50, INVITED), (40, INVITED), (30, CO_HOST), (20, INVITED), (10, INVITED))
    }
    runs = [[added[50], added[40]], [added[30]], [added[20], added[10]]]
    entries = await _entries(await _gphotos(client, family.host, family.group))
    assert [entry["photo_ids"] for entry in entries] == runs
    assert [entry["through"]["id"] for entry in entries] == [added[40], added[30], added[10]]
    inside = (datetime.fromisoformat(entries[0]["at"]) + timedelta(minutes=1)).isoformat()
    later = await _entries(await _gphotos(client, family.host, family.group, **{"from": inside}))
    assert [entry["photo_ids"] for entry in later] == runs[1:]


# --- one that comes and goes ----------------------------------------------------------------


async def test_waiting_published_binned_put_back_and_destroyed(client, capsys, db_session_factory):
    """New the moment it is published; gone from what is new the moment it is
    binned; back where it stood, so new only to someone who never passed it."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    lit = {"groups": [family.group], "gatherings": [family.open]}
    invited = await _person_id(db_session_factory, INVITED)
    photo = await _photo(db_session_factory, family.open, invited, publication_state=PublicationState.PENDING)
    for name in ("host", "co_host", "sharer"):  # the host can see it, and it is waiting: new to nobody
        assert await _new(client, getattr(family, name)) == NOTHING, name
    assert (await client.post(f"/media/{photo}/publish", headers=family.host)).status_code == 200
    assert await _new(client, family.host) == lit and await _new(client, family.co_host) == lit
    # The host reads to it; the co-host never opens the chat.
    await _marked(await _gmark(client, family.host, family.group, photo))
    assert (await client.post(f"/media/{photo}/remove", headers=family.host)).status_code == 200
    for name in ("host", "co_host", "invited", "sharer"):  # the host still sees it, in the bin
        assert await _new(client, getattr(family, name)) == NOTHING, name
        opened = await _opened(client, getattr(family, name), family.group)
        assert (opened["new_photos"], opened["newest_photo"]) == (False, None), name
    assert (await client.post(f"/media/{photo}/restore", headers=family.host)).status_code == 200
    assert await _new(client, family.host) == NOTHING
    assert await _new(client, family.co_host) == lit
    destroyed = await client.post(f"/media/{photo}/destroy", headers=family.host)
    assert destroyed.status_code < 300, destroyed.text
    assert await _new(client, family.co_host) == NOTHING
    assert (await _opened(client, family.co_host, family.group))["newest_photo"] is None


# --- hidden -----------------------------------------------------------------------------------


async def test_a_hidden_gatherings_photos_light_it_alone_and_its_link_says_whether_any_is_new(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("secret",))
    photo = await _added(db_session_factory, family.secret, INVITED, "2 hours")
    alone = {"groups": [], "gatherings": [family.secret]}
    # Before anyone has a place anywhere: that gathering's dot, for its own people alone.
    assert await _new(client, family.host) == alone
    for name in ("invited", "sharer", "excluded", "admin"):
        assert await _new(client, getattr(family, name)) == NOTHING, name
    said = await _plant(db_session_factory, family.container, ADMIN, "Morning", "1 hours")

    async def link(name: str) -> dict:
        (entry,) = await _entries(await _gphotos(client, getattr(family, name), family.group))
        assert set(entry) == {"id", "kind", "at", "place", "new"} and entry["kind"] == "photos_link", name
        return entry

    await _marked(await _gmark(client, family.host, family.group, said))  # past it, and it reads nothing there
    assert await _new(client, family.host) == alone
    opened = await _opened(client, family.host, family.group)
    assert (opened["new_photos"], opened["newest_photo"]["author"], opened["first_unread"]) == (False, None, None)
    assert (await link("host"))["new"] is True
    assert (await link("invited"))["new"] is False  # their own
    for name in ("sharer", "excluded", "admin"):
        assert await _entries(await _gphotos(client, getattr(family, name), family.group)) == [], name
    # Shown again: a link as it was passed, so still new in its own chat, and not in the group's.
    for name in ("excluded", "admin"):
        await _place(client, family, family.secret, name, "shared_with")
    assert await _runs(client, family.host, family.group) == [[photo]]
    assert await _new(client, family.host) == alone
    assert (await _opened(client, family.host, family.group))["new_photos"] is False
    # Hidden again, and read there.
    await _place(client, family, family.secret, "excluded", "left_out")
    await _marked(await _xmark(client, family.host, family.secret, photo))
    assert (await link("host"))["new"] is False
    assert await _new(client, family.host) == NOTHING
    # One more there: the link is new again, whichever of its photos it is.
    await _added(db_session_factory, family.secret, INVITED, "110 minutes")
    assert (await link("host"))["new"] is True
    # And one past the host's place in the group's chat still lights nothing there.
    later = await _added(db_session_factory, family.secret, INVITED, "50 minutes")
    await _marked(await _xmark(client, family.host, family.secret, later))
    assert await _new(client, family.host) == NOTHING
    await _added(db_session_factory, family.secret, INVITED, "30 minutes")
    assert await _new(client, family.host) == alone
    assert (await _opened(client, family.host, family.group))["new_photos"] is False


# --- where a chat opens ------------------------------------------------------------------------


async def test_the_page_opens_at_the_first_new_photo_with_what_stands_around_it(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    said = [await _plant(db_session_factory, family.container, ADMIN, f"No {n}", f"{100 - n} hours") for n in range(60)]

    async def page(**params) -> tuple[dict, list[str]]:
        answer = await _answer(await _gread(client, family.host, family.group, **params))
        return answer, [item["id"] for item in answer["items"]]

    await _marked(await _gmark(client, family.host, family.group, said[29]))
    first = await _added(db_session_factory, family.open, INVITED, "70.5 hours")  # between 29 and 30
    opened, items = await page(open="true", limit=30)
    assert (opened["first_unread"], opened["unread"]) == (first, 30)
    assert items == said[10:40]
    assert (await page(before=opened["older"]))[1] == said[:10]
    assert (await page(after=opened["newer"]))[1] == said[40:]
    # The smallest page still begins and goes on where the photo stands.
    small, items = await page(open="true", limit=1)
    assert small["first_unread"] == first and items == [said[30]]
    assert (await page(before=small["older"], limit=100))[1] == said[:30]
    # At one message past it, the page may begin beyond the first new one, and then it has none.
    far = await _opened_at(client, family.host, family.group, said[55])
    assert (far["at"], far["first_unread"], far["first_unread_at"], far["new_photos"]) == (said[55], None, None, True)
    near = await _opened_at(client, family.host, family.group, said[35])
    assert near["first_unread"] == first
    # Read past every message: only the photo below them is new, and nothing stands after it.
    await _marked(await _gmark(client, family.host, family.group, said[-1]))
    last = await _added(db_session_factory, family.open, INVITED, "1 hour")
    opened, items = await page(open="true")
    assert (opened["first_unread"], opened["unread"]) == (last, 0)
    assert (opened["new_messages"], opened["new_photos"]) == (False, True)
    assert items == said[-20:] and opened["newer"] is None and opened["older"]
    small, items = await page(open="true", limit=1)
    assert items == [] and small["newer"] is None
    assert (await page(before=small["older"], limit=1))[1] == [said[-1]]


async def test_a_chat_of_photos_alone_opens_at_the_first_new_one(client, capsys, db_session_factory, a_year_of_photos):
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    one = await _added(db_session_factory, family.open, INVITED, "5 hours")
    two = await _added(db_session_factory, family.open, INVITED, "1 hour")
    opened = await _opened(client, family.host, family.group)  # no place yet
    assert (opened["items"], opened["first_unread"], opened["new_photos"]) == ([], None, True)
    await _marked(await _gmark(client, family.host, family.group, one))
    opened = await _opened(client, family.host, family.group)
    assert (opened["items"], opened["older"], opened["newer"]) == ([], None, None)
    assert (opened["first_unread"], opened["new_photos"], opened["new_messages"]) == (two, True, False)


async def test_both_kinds_new_are_said_apart_and_the_newest_photo_is_named_where_it_shows(
    client, capsys, db_session_factory, a_year_of_photos
):
    family = await _family(client, capsys, db_session_factory)
    read = await _plant(db_session_factory, family.container, ADMIN, "Morning", "5 hours")
    await _marked(await _gmark(client, family.host, family.group, read))
    await _added(db_session_factory, family.open, INVITED, "4 hours")
    unread = await _plant(db_session_factory, family.container, ADMIN, "Snow!", "3 hours")
    await _added(db_session_factory, family.open, MEMBER, "2 hours")  # the host's own: newest, and not new
    opened = await _opened(client, family.host, family.group)
    assert (opened["unread"], opened["new_messages"], opened["new_photos"]) == (1, True, True)
    assert opened["newest_photo"]["author"] == {"display_name": "member", "is_self": True}
    # A hidden gathering's is a link: the newest, and it names nobody. To whom it is hidden from, it is not there.
    await _added(db_session_factory, family.secret, INVITED, "1 hour")
    before, opened = opened["newest_photo"], await _opened(client, family.host, family.group)
    assert opened["newest_photo"]["author"] is None and opened["newest_photo"]["at"] > before["at"]
    for name in ("admin", "excluded", "sharer"):
        there = (await _opened(client, getattr(family, name), family.group))["newest_photo"]
        assert there == {**before, "author": {"display_name": "member", "is_self": False}}, name
    await _marked(await _gmark(client, family.host, family.group, unread))
    opened = await _opened(client, family.host, family.group)
    assert (opened["new_messages"], opened["new_photos"]) == (False, False)


async def test_messages_in_the_chat_are_untouched_by_a_photo(client, capsys, db_session_factory):
    """No item, no number and no cursor: the page is the messages', as it was."""
    family = await _family(client, capsys, db_session_factory, gatherings=("open",))
    await _sent(await _gsend(client, family.admin, family.group, "Hello"))
    await _sent(await _xsend(client, family.host, family.open, "And here"))
    before = await _answer(await _gread(client, family.host, family.group))
    await _photo(db_session_factory, family.open, await _person_id(db_session_factory, INVITED))
    after = await _answer(await _gread(client, family.host, family.group))
    assert {**after, "as_of": None, "photos": None} == {**before, "as_of": None, "photos": None}
    assert after["photos"] != before["photos"]
    checked = await _answer(await _gread(client, family.host, family.group, since=before["as_of"]))
    assert _chat_api().LINK not in {item["kind"] for item in checked["items"]} and checked["photos"] == after["photos"]

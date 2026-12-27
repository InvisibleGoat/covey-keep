"""Alerts: who hears of what, when, and in what words (CK-119;
decisions/2026-12-26-alerts.md).

THE RULE THAT MATTERS MOST: no alert reaches anyone who couldn't see the thing
in the app, and a gathering kept a surprise from someone is never named in one.
Every test here goes through the real routes and the real sender, against a
pretend push service that keeps what it was given (`Service`). The devices, the
routes and the switch are tests/test_alert_devices.py's; the locking and the
carrying tests/test_push.py's."""

import asyncio
import json
import logging
from datetime import datetime, time, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.models import AlertEvent
from app.services import alert_events, alerts, push
from app.services.push import Answer, Outcome
from tests.test_account_deletion import delete_account
from tests.test_chat import _gsend, _remove_message, _sent, _xsend
from tests.test_chat_new_photos import _added
from tests.test_chat_reading import _gmark, _marked, _xmark
from tests.test_chat_timeline import (  # noqa: F401 — the fixture
    CO_HOST,
    INVITED,
    OUTSIDER,
    Family,
    _family,
    _place,
    a_year_of_photos,
)
from tests.test_gatherings import _signed_in_headers
from tests.test_group_gatherings import _create_in_group
from tests.test_group_links import _approve, _decline, _join, _make, _requests, _token_of
from tests.test_group_membership import MEMBER, _appoint, _leave
from tests.test_outside_invitations import _let_in, _on

THEIR_PUBLIC, THEIR_PRIVATE = push.new_pair()
THEIR_SECRET = "BTBZMqHH6r4Tts7J_aSIgg"
SEATS = ("host", "co_host", "invited", "admin", "sharer", "excluded", "stranger")
JUST = timedelta(seconds=11)  # past a message's wait
PHOTOS = timedelta(seconds=61)  # past a batch's


class Service:
    """A pretend push service: what each device was given, and what it says."""

    def __init__(self):
        self.heard: list[tuple[str, dict, int, bool]] = []
        self.payloads: list[bytes] = []
        self.answers: dict[str, Answer] = {}
        self.slowly = 0.0

    async def carry(self, to, payload: bytes, ttl: int, urgent: bool) -> Answer:
        name = to.address.rsplit("/", 1)[1]
        self.payloads.append(payload)
        await asyncio.sleep(self.slowly)
        self.heard.append((name, json.loads(payload), ttl, urgent))
        return self.answers.get(name, Answer(Outcome.SENT, 201))

    def take(self) -> dict[str, tuple[str, str]]:
        """Each device's one alert since the last time, as its two lines. Two
        for one device is a failure of whoever asks."""
        heard, self.heard = self.heard, []
        names = [name for name, *_ in heard]
        assert len(names) == len(set(names)), names
        return {name: (said["title"], said["body"]) for name, said, *_ in heard}


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(settings, "alerts_mode", "on")
    monkeypatch.setattr(settings, "alerts_public_key", push.new_pair()[0])
    alert_events.turn(True)
    yield
    alert_events.turn(False)


@pytest.fixture
def service():
    return Service()


async def _home(client, capsys, db_session_factory, *, gatherings=("open",)) -> Family:
    """The timeline's family, with nothing of its making left to tell of."""
    family = await _family(client, capsys, db_session_factory, gatherings=gatherings)
    async with db_session_factory() as db:
        await alert_events.forget(db)
        await db.commit()
    return family


async def _turn_on(client, headers, name: str, *, words: bool = False) -> None:
    done = await client.put(
        "/me/alerts/device",
        json={"address": f"https://fcm.googleapis.com/fcm/send/{name}", "p256dh": THEIR_PUBLIC, "auth": THEIR_SECRET},
        headers=headers,
    )
    assert done.status_code == 200, done.text
    if words:
        done = await client.patch("/me/alerts/device", json={"shows_words": True}, headers=headers)
        assert done.status_code == 200, done.text


async def _everyone_on(client, family: Family, *, words: tuple[str, ...] = ()) -> None:
    for seat in SEATS:
        await _turn_on(client, getattr(family, seat), seat, words=seat in words)


async def _choose(client, headers, **choices) -> None:
    done = await client.patch("/me/alerts", json=choices, headers=headers)
    assert done.status_code == 200, done.text


async def _mute(client, headers, where: str, on: bool = True) -> None:
    done = await client.put(f"/{where}/chat/mute", json={"on": on}, headers=headers)
    assert done.status_code == 204, done.text


async def _told(db_session_factory, service: Service, after: timedelta = JUST) -> dict[str, tuple[str, str]]:
    """One pass of the sender, `after` from now, and what it sent."""
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    await alerts.tell_everyone(db_session_factory, service.carry, now + after)
    return service.take()


async def _waiting(db_session_factory) -> int:
    async with db_session_factory() as db:
        return await db.scalar(text("SELECT count(*) FROM alert_events"))


async def _published(db_session_factory, media_ids: list[str]) -> None:
    """These planted photos told of, as whoever publishes one tells of it."""
    async with db_session_factory() as db:
        await alert_events.photos_published(db, [UUID(one) for one in media_ids])
        await db.commit()


async def _photos(db_session_factory, gathering_id: str, address: str, how_many: int = 1) -> list[str]:
    made = [await _added(db_session_factory, gathering_id, address, f"{how_many - n} seconds") for n in range(how_many)]
    await _published(db_session_factory, made)
    return made


async def _aged(db_session_factory, by: timedelta) -> None:
    """Everything waiting, and every device, as if that much earlier."""
    async with db_session_factory() as db:
        await db.execute(text("UPDATE alert_devices SET created_at = created_at - CAST(:by AS interval)"), {"by": by})
        await db.execute(text("UPDATE alert_events SET created_at = created_at - CAST(:by AS interval), due_at = due_at - CAST(:by AS interval)"), {"by": by})
        await db.commit()


HIDDEN = ("CoveyKeep", "You have something new")


# --- a message, by seat ------------------------------------------------------------------


async def test_a_message_in_the_groups_chat_tells_its_members_and_never_its_writer(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    sent = await _sent(await _gsend(client, family.invited, family.group, "Pie or cake?"))
    # Not before its ten seconds, so a chat that is open has read it.
    assert await _told(db_session_factory, service, timedelta(seconds=8)) == {}
    async with db_session_factory() as db:
        name = await db.scalar(text("SELECT name FROM groups WHERE id = :g"), {"g": UUID(family.group)})
    said = (name, "New message from ingrid")
    heard = await _told(db_session_factory, service)
    assert heard == {seat: said for seat in ("host", "co_host", "admin", "sharer", "excluded")}
    # Where it opens, in ids alone; and it is told of once.
    assert await _told(db_session_factory, service, timedelta(hours=1)) == {}
    assert await _waiting(db_session_factory) == 0
    (payload,) = {bytes(one) for one in service.payloads}
    assert json.loads(payload) == {
        "title": name,
        "body": "New message from ingrid",
        "to": f"/groups/{family.group}/chat?at={sent['id']}",
        "tag": json.loads(payload)["tag"],
        "of": family.container,
    }
    assert b"Pie or cake" not in payload


async def test_a_gatherings_message_tells_those_in_it_once_as_the_gatherings(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _on(client, family.host, family.open)
    outsider = await _let_in(client, capsys, family.host, family.open, OUTSIDER)
    await _everyone_on(client, family)
    await _turn_on(client, outsider, "outsider")
    sent = await _sent(await _xsend(client, family.co_host, family.open, "Bring chairs"))
    # The family chat shows it too, and nobody hears of it twice; a member who
    # only sees the photos, or has no part in it, hears nothing.
    said = ("Christmas Eve", "New message from cohost")
    assert await _told(db_session_factory, service) == {
        "host": said,
        "invited": said,
        "admin": said,
        "outsider": said,
    }
    assert {json.loads(p)["to"] for p in service.payloads} == {f"/gatherings/{family.open}/chat?at={sent['id']}"}
    assert await _told(db_session_factory, service, timedelta(hours=1)) == {}


# --- a hidden gathering ------------------------------------------------------------------


def _nothing_named(service: Service, *never: str) -> None:
    """Every payload so far: its two lines the hidden two, and nothing of the
    gathering, its people or its words anywhere else in it."""
    for payload in service.payloads:
        said = json.loads(payload)
        assert (said["title"], said["body"]) == HIDDEN
        for word in never:
            assert word.lower() not in payload.decode().lower(), word


async def test_a_hidden_gatherings_alert_names_nothing_and_goes_to_those_in_it_alone(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=("secret",))
    await _everyone_on(client, family, words=("host", "co_host", "admin", "excluded"))
    await _sent(await _xsend(client, family.invited, family.secret, "He suspects nothing"))
    # The switch for words is on for the two who hear it, and changes nothing.
    assert await _told(db_session_factory, service) == {"host": HIDDEN, "co_host": HIDDEN}
    await _photos(db_session_factory, family.secret, INVITED, 2)
    async with db_session_factory() as db:  # and the photos of it, past the message's ten minutes
        await db.execute(text("DELETE FROM alert_holds"))
        await db.commit()
    assert await _told(db_session_factory, service, PHOTOS) == {"host": HIDDEN, "co_host": HIDDEN}
    _nothing_named(service, "Dad's 60th", "ingrid", INVITED, "suspects")


async def test_a_gathering_hidden_between_the_act_and_the_send_is_already_hidden(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family, words=SEATS)
    await _sent(await _xsend(client, family.invited, family.open, "Now it's a surprise for Ada"))
    await _place(client, family, family.open, "admin", "left_out")
    assert await _told(db_session_factory, service) == {"host": HIDDEN, "co_host": HIDDEN}
    _nothing_named(service, "Christmas", "ingrid", "surprise")


async def test_a_gathering_shown_again_before_the_send_is_named(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=("secret",))
    await _everyone_on(client, family)
    await _sent(await _xsend(client, family.invited, family.secret, "The secret's out"))
    await _place(client, family, family.secret, "excluded", "shared_with")
    await _place(client, family, family.secret, "admin", "shared_with")
    said = ("Dad's 60th", "New message from ingrid")
    assert await _told(db_session_factory, service) == {"host": said, "co_host": said}


async def test_an_invitation_to_a_hidden_gathering_names_nothing(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    await _create_in_group(
        client,
        family.host,
        family.group,
        title="Dad's 60th",
        invited=[family.places["invited"]],
        left_out=[family.places["excluded"]],
    )
    assert await _told(db_session_factory, service) == {"invited": HIDDEN}
    _nothing_named(service, "Dad's", "member", MEMBER)


# --- what happened between the act and the send --------------------------------------------


async def test_someone_who_can_no_longer_read_it_hears_nothing(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    await _sent(await _gsend(client, family.host, family.group, "In the family"))
    await _sent(await _xsend(client, family.host, family.open, "In the gathering"))
    await _place(client, family, family.open, "admin", "shared_with")  # no longer invited
    assert (await _leave(client, family.excluded, family.group)).status_code == 204
    done = await client.delete(f"/groups/{family.group}/members/{family.places['sharer']}", headers=family.admin)
    assert done.status_code == 204, done.text
    assert (await delete_account(client, family.co_host)).status_code == 204
    service.take()
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    await alerts.tell_everyone(db_session_factory, service.carry, now + JUST)
    heard = [(name, said["title"], said["body"]) for name, said, *_ in service.heard]
    assert sorted(name for name, *_ in heard) == ["admin", "invited", "invited"]
    assert [title for name, title, _ in heard if name == "admin"] != ["Christmas Eve"]


async def test_what_they_have_read_by_then_is_not_sent(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    said = await _sent(await _xsend(client, family.host, family.open, "Read anywhere"))
    await _marked(await _xmark(client, family.co_host, family.open, said["id"]))  # in its own chat
    await _marked(await _gmark(client, family.invited, family.group, said["id"]))  # or in the family's
    assert set(await _told(db_session_factory, service)) == {"admin"}


async def test_a_message_deleted_or_taken_down_first_sends_nothing(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family, words=SEATS)
    own = await _sent(await _gsend(client, family.host, family.group, "Never mind"))
    others = await _sent(await _xsend(client, family.invited, family.open, "Oh dear"))
    assert (await _remove_message(client, family.host, own["id"])).status_code == 204
    assert (await _remove_message(client, family.host, others["id"])).status_code == 204
    assert await _told(db_session_factory, service) == {}
    assert await _waiting(db_session_factory) == 0


# --- what each person chose ------------------------------------------------------------------


async def test_a_kind_turned_off_a_muted_chat_and_quiet_hours_send_nothing_and_save_nothing(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    here = datetime.now(timezone.utc)
    await _choose(client, family.admin, messages=False)
    await _mute(client, family.co_host, f"groups/{family.group}")
    # The clock on this person's wall, from an hour ago until an hour on.
    await _choose(
        client,
        family.sharer,
        quiet_hours={"from": f"{here - timedelta(hours=1):%H:%M}", "to": f"{here + timedelta(hours=1):%H:%M}"},
    )
    await _sent(await _gsend(client, family.host, family.group, "To the family"))
    assert set(await _told(db_session_factory, service)) == {"invited", "excluded"}
    # Nothing was kept for them: turned back on, they hear of what comes next.
    await _choose(client, family.admin, messages=True)
    await _mute(client, family.co_host, f"groups/{family.group}", False)
    await _choose(client, family.sharer, quiet_hours=None)
    assert await _told(db_session_factory, service, timedelta(hours=2)) == {}
    assert await _waiting(db_session_factory) == 0


async def test_muting_the_family_chat_does_not_mute_its_gatherings_nor_one_the_other(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    await _mute(client, family.invited, f"groups/{family.group}")
    await _mute(client, family.co_host, f"gatherings/{family.open}")
    await _sent(await _gsend(client, family.host, family.group, "In the family chat"))
    assert set(await _told(db_session_factory, service)) == {"co_host", "admin", "sharer", "excluded"}
    await _sent(await _xsend(client, family.host, family.open, "In the gathering's"))
    assert set(await _told(db_session_factory, service)) == {"invited", "admin"}
    await _photos(db_session_factory, family.open, MEMBER)
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM alert_holds"))
        await db.commit()
    assert set(await _told(db_session_factory, service, PHOTOS)) == {"invited", "admin", "sharer", "excluded"}


CHICAGO = "America/Chicago"


@pytest.mark.parametrize(
    "zone, start, end, at, quiet",
    [
        # across midnight, the first minute in and the last one out
        (CHICAGO, "22:00", "07:00", "2026-07-02T03:00:00", True),  # 10:00 pm
        (CHICAGO, "22:00", "07:00", "2026-07-02T02:59:59", False),
        (CHICAGO, "22:00", "07:00", "2026-07-02T05:30:00", True),  # half past midnight
        (CHICAGO, "22:00", "07:00", "2026-07-02T11:59:59", True),
        (CHICAGO, "22:00", "07:00", "2026-07-02T12:00:00", False),  # 7:00 am
        # inside one day
        (CHICAGO, "13:00", "15:00", "2026-07-02T19:00:00", True),
        (CHICAGO, "13:00", "15:00", "2026-07-02T20:00:00", False),
        # the same UTC minute, before and after the clock changes there
        (CHICAGO, "22:00", "07:00", "2026-03-08T12:30:00", False),  # 7:30, summer from that night
        (CHICAGO, "22:00", "07:00", "2026-03-07T12:30:00", True),  # 6:30, the morning before
        (CHICAGO, "01:15", "01:45", "2026-11-01T06:30:00", True),  # 1:30, the first time
        (CHICAGO, "01:15", "01:45", "2026-11-01T07:30:00", True),  # and again
        (CHICAGO, "02:15", "02:45", "2026-03-08T08:30:00", False),  # 3:30: 2:30 never came
        # someone east of UTC, no zone kept, and one the database no longer knows
        ("Asia/Kolkata", "22:00", "07:00", "2026-07-01T16:30:00", True),
        (None, "22:00", "07:00", "2026-07-01T22:00:00", True),
        ("Not/AZone", "22:00", "07:00", "2026-07-01T21:59:00", False),
        (CHICAGO, None, None, "2026-07-02T05:30:00", False),
    ],
)
def test_quiet_hours_are_the_clock_on_the_persons_wall(zone, start, end, at, quiet):
    now = datetime.fromisoformat(at).replace(tzinfo=timezone.utc)
    between = [None if one is None else time.fromisoformat(one) for one in (start, end)]
    assert alerts.is_quiet(now, zone, *between) is quiet


# --- once, and not too often --------------------------------------------------------------------


async def test_after_one_alert_from_a_chat_the_next_waits_until_it_is_read_or_ten_minutes(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory)
    for seat in ("invited", "co_host"):
        await _turn_on(client, getattr(family, seat), seat)
    first = await _sent(await _gsend(client, family.host, family.group, "One"))
    assert set(await _told(db_session_factory, service)) == {"invited", "co_host"}
    await _sent(await _gsend(client, family.host, family.group, "Two"))
    await _sent(await _gsend(client, family.admin, family.group, "Three"))
    # Another chat is another chat.
    await _sent(await _xsend(client, family.host, family.open, "Elsewhere"))
    assert await _told(db_session_factory, service) == {
        seat: ("Christmas Eve", "New message from member") for seat in ("invited", "co_host")
    }
    # One has read the first; it need not be the others.
    await _marked(await _gmark(client, family.invited, family.group, first["id"]))
    heard = await _told(db_session_factory, service, timedelta(seconds=40))
    assert {name: body for name, (_, body) in heard.items()} == {"invited": "2 new messages"}
    assert await _told(db_session_factory, service, timedelta(minutes=9)) == {}
    heard = await _told(db_session_factory, service, timedelta(minutes=11))
    assert {name: body for name, (_, body) in heard.items()} == {"co_host": "2 new messages"}
    assert await _waiting(db_session_factory) == 0


async def test_messages_written_meanwhile_are_told_of_together_and_never_to_an_open_chat(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    for seat in ("invited", "co_host"):
        await _turn_on(client, getattr(family, seat), seat)
    first = await _sent(await _gsend(client, family.host, family.group, "One"))
    await _aged(db_session_factory, timedelta(seconds=9))
    second = await _sent(await _gsend(client, family.host, family.group, "Two"))
    # This one's chat is open: it read the first, and the second is a moment old.
    await _marked(await _gmark(client, family.co_host, family.group, first["id"]))
    heard = await _told(db_session_factory, service, timedelta(seconds=2))
    assert {name: body for name, (_, body) in heard.items()} == {"invited": "2 new messages"}
    assert json.loads(service.payloads[0])["to"].endswith(f"?at={first['id']}")  # where they left off
    await _marked(await _gmark(client, family.co_host, family.group, second["id"]))
    assert await _told(db_session_factory, service) == {}
    assert await _waiting(db_session_factory) == 0


async def test_two_workers_at_once_send_each_alert_once(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    await _sent(await _gsend(client, family.host, family.group, "One"))
    await _sent(await _xsend(client, family.host, family.open, "Another"))
    service.slowly = 0.2
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    await asyncio.gather(
        *(alerts.tell_everyone(db_session_factory, service.carry, now + JUST) for _ in range(2))
    )
    heard = [(name, said["of"]) for name, said, *_ in service.heard]
    assert len(heard) == len(set(heard)) == 5 + 3
    assert await _waiting(db_session_factory) == 0


async def test_a_worker_that_looks_while_another_is_sending_leaves_it_alone(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    await _sent(await _gsend(client, family.host, family.group, "One"))
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    service.slowly = 1.0
    sending = asyncio.create_task(alerts.tell_everyone(db_session_factory, service.carry, now + JUST))
    while not service.payloads:
        await asyncio.sleep(0.01)
    other = Service()
    assert not await alerts.tell_everyone(db_session_factory, other.carry, now + JUST)
    assert not sending.done() and other.payloads == []
    await sending
    assert len(service.take()) == 5


async def test_what_a_worker_died_with_is_taken_up_again_and_not_before(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "invited")
    await _sent(await _gsend(client, family.host, family.group, "One"))
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
        assert await alerts._claim(db, now + JUST) is not None  # and it was never heard from again
    assert await _told(db_session_factory, service, timedelta(minutes=1)) == {}
    assert set(await _told(db_session_factory, service, timedelta(minutes=3))) == {"invited"}


# --- photos ---------------------------------------------------------------------------------------


async def test_a_persons_photos_are_one_alert_to_everyone_who_can_see_them(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    await _photos(db_session_factory, family.open, INVITED, 3)
    await _photos(db_session_factory, family.open, CO_HOST)
    assert await _told(db_session_factory, service, timedelta(seconds=50)) == {}
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    await alerts.tell_everyone(db_session_factory, service.carry, now + PHOTOS)
    first = {}
    for name, said, _, urgent in service.heard:
        first.setdefault(name, (said["title"], said["body"], said["to"]))
        assert urgent is False
    three = ("Christmas Eve", "ingrid added 3 photos", f"/gatherings/{family.open}#photos")
    # Someone who only sees the photos is told of them too; the one who added
    # them is told of the other's alone.
    assert first == {
        "host": three,
        "co_host": three,
        "admin": three,
        "sharer": three,
        "excluded": three,
        "invited": ("Christmas Eve", "cohost added a photo", f"/gatherings/{family.open}#photos"),
    }
    assert len(service.heard) == len(first)  # the other batch waits its ten minutes
    service.take()
    heard = await _told(db_session_factory, service, timedelta(minutes=12))
    assert heard == {
        seat: ("Christmas Eve", "cohost added a photo") for seat in ("host", "admin", "sharer", "excluded")
    }


async def test_a_member_who_joined_once_it_was_over_hears_nothing_of_a_gatherings_photos(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    """In the group, with no place in the gathering: neither invited, nor only
    seeing its photos, nor left out, so nothing hides it and they can't see it."""
    family = await _home(client, capsys, db_session_factory)
    async with db_session_factory() as db:
        await db.execute(text("UPDATE occurrences SET starts_at = now() - interval '2 days', ends_at = NULL"))
        await db.commit()
    token = _token_of((await _make(client, family.admin, family.group)).json())
    await _join(client, family.stranger, token)
    (request,) = (await _requests(client, family.admin, family.group)).json()["join_requests"]
    assert (await _approve(client, family.admin, family.group, request["id"])).status_code == 200
    async with db_session_factory() as db:  # before the photo by more than the moment this takes
        await db.execute(text("UPDATE memberships SET created_at = created_at - interval '1 hour'"))
        await db.commit()
    await _told(db_session_factory, service)
    await _everyone_on(client, family)
    assert (await client.get(f"/gatherings/{family.open}/media", headers=family.stranger)).status_code == 404
    await _photos(db_session_factory, family.open, INVITED)
    await _sent(await _xsend(client, family.invited, family.open, "They came after"))
    everyone = {"host", "co_host", "admin", "sharer", "excluded"}
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    await alerts.tell_everyone(db_session_factory, service.carry, now + PHOTOS)
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM alert_holds"))
        await db.commit()
    await alerts.tell_everyone(db_session_factory, service.carry, now + timedelta(minutes=3))
    assert {name for name, *_ in service.heard} == everyone


async def test_a_batch_is_told_of_a_minute_after_its_last_and_five_after_its_first(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _turn_on(client, family.host, "host")
    await _photos(db_session_factory, family.open, INVITED)
    await _aged(db_session_factory, timedelta(seconds=55))
    await _photos(db_session_factory, family.open, INVITED)
    assert await _told(db_session_factory, service, timedelta(seconds=10)) == {}  # still adding
    assert (await _told(db_session_factory, service, PHOTOS))["host"][1] == "ingrid added 2 photos"
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM alert_holds"))
        await db.commit()
    # Someone who goes on adding for longer than five minutes.
    await _photos(db_session_factory, family.open, INVITED)
    await _aged(db_session_factory, timedelta(minutes=4, seconds=50))
    await _photos(db_session_factory, family.open, INVITED)
    assert await _told(db_session_factory, service, timedelta(seconds=5)) == {}
    assert (await _told(db_session_factory, service, timedelta(seconds=12)))["host"][1] == "ingrid added 2 photos"


async def test_a_photo_taken_down_or_read_first_sends_nothing_and_one_put_back_neither(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    gone, back = await _photos(db_session_factory, family.open, INVITED, 2)
    for one in (gone, back):
        assert (await client.post(f"/media/{one}/remove", headers=family.invited)).status_code == 200
    assert (await client.post(f"/media/{back}/restore", headers=family.invited)).status_code == 200
    assert await _waiting(db_session_factory) == 0
    assert await _told(db_session_factory, service, PHOTOS) == {}
    (seen,) = await _photos(db_session_factory, family.open, INVITED)
    await _marked(await _xmark(client, family.host, family.open, seen))
    await _marked(await _gmark(client, family.sharer, family.group, seen))
    assert set(await _told(db_session_factory, service, PHOTOS)) == {"co_host", "admin", "excluded"}


async def test_photos_the_host_publishes_are_told_of_then_and_not_to_the_host(
    client, capsys, db_session_factory, a_year_of_photos, on, service
):
    from app.models.enums import PublicationState

    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    waiting = [
        await _added(db_session_factory, family.open, INVITED, "1 hour", publication_state=PublicationState.PENDING)
        for _ in range(3)
    ]
    assert await _told(db_session_factory, service, PHOTOS) == {}
    assert (await client.post(f"/media/{waiting[0]}/publish", headers=family.host)).status_code == 200
    batch = await client.post(
        f"/gatherings/{family.open}/media/publish", json={"media_ids": waiting[1:]}, headers=family.host
    )
    assert batch.status_code == 200, batch.text
    said = ("Christmas Eve", "ingrid added 3 photos")
    assert await _told(db_session_factory, service, PHOTOS) == {
        seat: said for seat in ("co_host", "admin", "sharer", "excluded")
    }


# --- invitations ------------------------------------------------------------------------------------


async def test_an_invitation_tells_the_invited_and_nobody_else(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    made = await _create_in_group(
        client, family.host, family.group, title="New Year", invited=[family.places["invited"], family.places["admin"]], left_out=[]
    )
    said = ("New Year", "member invited you")
    assert await _told(db_session_factory, service) == {"invited": said, "admin": said}
    assert json.loads(service.payloads[0])["to"] == f"/gatherings/{made['id']}"
    # One more, later: that one alone.
    await _place(client, family, made["id"], "sharer", "invited")
    assert await _told(db_session_factory, service) == {"sharer": said}
    # Invited, and no longer by the time it would be sent; and asked twice.
    await _place(client, family, made["id"], "excluded", "invited")
    await _place(client, family, made["id"], "excluded", "invited")
    await _place(client, family, made["id"], "excluded", "shared_with")
    assert await _told(db_session_factory, service) == {}
    # The whole group, and who has turned invitations off.
    await _choose(client, family.admin, invitations=False)
    await _create_in_group(client, family.host, family.group, title="Easter")
    assert set(await _told(db_session_factory, service)) == {"co_host", "invited", "sharer", "excluded"}


async def test_someone_invited_who_leaves_the_group_first_hears_nothing_of_it(
    client, capsys, db_session_factory, on, service
):
    """Their place in the gathering stays theirs; the alert is for the group's."""
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    await _create_in_group(client, family.host, family.group, title="Easter")
    assert (await _leave(client, family.invited, family.group)).status_code == 204
    assert set(await _told(db_session_factory, service)) == {"co_host", "admin", "sharer", "excluded"}


async def test_a_group_a_newcomer_joins_invites_them_by_its_rule_and_says_only_theyre_in(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _create_in_group(client, family.host, family.group, title="Easter")
    await _everyone_on(client, family)
    await _told(db_session_factory, service)
    newcomer = family.stranger
    token = _token_of((await _make(client, family.admin, family.group)).json())
    assert (await _join(client, newcomer, token)).json()["status"] == "requested"
    async with db_session_factory() as db:
        group = await db.scalar(text("SELECT name FROM groups WHERE id = :g"), {"g": UUID(family.group)})
    # The admin runs it, and so would a co-admin; a member who doesn't, hears nothing.
    assert await _told(db_session_factory, service) == {"admin": (group, "stranger asked to join")}
    assert json.loads(service.payloads[-1])["to"] == f"/groups/{family.group}/people"
    (request,) = (await _requests(client, family.admin, family.group)).json()["join_requests"]
    assert (await _approve(client, family.admin, family.group, request["id"])).status_code == 200
    assert await _told(db_session_factory, service) == {"stranger": (group, "You're in")}
    assert json.loads(service.payloads[-1])["to"] == f"/groups/{family.group}"


async def test_a_request_decided_first_or_declined_tells_nobody_and_a_co_admin_hears_of_one(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    assert (await _appoint(client, family.admin, family.group, family.places["sharer"])).status_code in (200, 201)
    await _everyone_on(client, family)
    token = _token_of((await _make(client, family.admin, family.group)).json())
    await _join(client, family.stranger, token)
    (request,) = (await _requests(client, family.admin, family.group)).json()["join_requests"]
    assert (await _decline(client, family.admin, family.group, request["id"])).status_code == 200
    assert await _told(db_session_factory, service) == {}
    await _join(client, family.stranger, token)
    await _choose(client, family.admin, requests=False)
    assert set(await _told(db_session_factory, service)) == {"sharer"}


# --- the words -----------------------------------------------------------------------------------------


async def test_a_messages_words_are_on_the_devices_that_chose_them_and_no_other(
    client, capsys, db_session_factory, on, service, caplog
):
    caplog.set_level(logging.DEBUG)
    family = await _home(client, capsys, db_session_factory)
    await _turn_on(client, family.invited, "phone", words=True)
    tablet = await _signed_in_headers(client, capsys, INVITED)
    await _turn_on(client, tablet, "tablet")
    caplog.clear()
    await _sent(await _xsend(client, family.host, family.open, "The spare key is under\nthe  blue pot"))
    async with db_session_factory() as db:  # in the row that waits: an id
        (row,) = (await db.execute(text("SELECT to_jsonb(e) FROM alert_events e"))).scalars()
    assert "key" not in json.dumps(row) and "member" not in json.dumps(row)
    assert await _told(db_session_factory, service) == {
        "phone": ("Christmas Eve", "member: The spare key is under the blue pot"),
        "tablet": ("Christmas Eve", "New message from member"),
    }
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM alert_holds"))
        await db.commit()
    await _sent(await _xsend(client, family.host, family.open, "And another thing"))
    await _sent(await _xsend(client, family.co_host, family.open, "Got it"))
    heard = await _told(db_session_factory, service)
    assert heard == {
        "phone": ("Christmas Eve", "2 new messages. cohost: Got it"),
        "tablet": ("Christmas Eve", "2 new messages"),
    }
    for word in ("spare key", "another thing", "Got it", "Christmas", "fcm.googleapis", THEIR_PUBLIC, THEIR_SECRET):
        assert word not in caplog.text, word
    assert "alerts: 2 sent, 0 put off, 0 let go, 0 device(s) gone" in caplog.text


FAMILY = "\U0001f468\u200d\U0001f469\u200d\U0001f467\u200d\U0001f466"  # one emoji, seven characters
WAVE = "\U0001f44b\U0001f3fd"  # a hand and its skin tone
FLAG = "\U0001f1fa\U0001f1f8"
HEART = "\u2764\ufe0f"


@pytest.mark.parametrize("whole", [FAMILY, WAVE, FLAG, HEART, "e\u0301", "\U0001f3f4\U000e0067\U000e0062\U000e007f"])
def test_a_long_message_is_cut_and_never_inside_what_is_one_character(whole):
    for before in range(120 - len(whole) - 3, 121):
        said = alerts.cut("a" * before + whole * 3 + " and more" * 9, 120)
        assert len(said) <= 120 and said.endswith("…")
        kept = said[:-1].removeprefix("a" * min(before, len(said) - 1)).rstrip()
        assert kept == whole * (len(kept) // len(whole)) or kept.startswith(whole * 3), (before, kept)


def test_what_fits_is_left_whole_and_a_run_of_flags_keeps_its_pairs():
    assert alerts.cut("x" * 120, 120) == "x" * 120
    assert alerts.cut("x" * 121, 120) == "x" * 119 + "…"
    assert alerts.cut(FLAG * 80, 120) == FLAG * 59 + "…"
    assert alerts.cut("\u200d" * 200, 120) == "…"
    assert alerts.of_messages("Anna", 1, None) == "New message from Anna"
    assert alerts.of_messages("Anna", 3, None) == "3 new messages"
    assert alerts.of_messages("Anna", 1, "Hi") == "Anna: Hi"
    assert alerts.of_messages("Anna", 3, "Hi") == "3 new messages. Anna: Hi"
    assert (alerts.of_photos("Anna", 1), alerts.of_photos("Anna", 7)) == ("Anna added a photo", "Anna added 7 photos")


async def test_the_longest_alert_there_can_be_fits_what_a_service_takes(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory)
    await _turn_on(client, family.invited, "invited", words=True)
    async with db_session_factory() as db:
        await db.execute(text("UPDATE gatherings SET title = :t"), {"t": FAMILY * 60})
        await db.execute(text("UPDATE people SET display_name = :n WHERE email = :e"), {"n": FAMILY * 20, "e": MEMBER})
        await db.commit()
    await _sent(await _xsend(client, family.host, family.open, FAMILY * 300))
    await _told(db_session_factory, service)
    (payload,) = service.payloads
    # Mozilla's is the least any maker names, for a device it reaches through another's.
    assert len(payload) < 2744 and len(push.lock(payload, THEIR_PUBLIC, THEIR_SECRET)) < 4096


# --- a service that doesn't take it -----------------------------------------------------------------------


async def test_an_address_that_is_gone_ends_its_device_and_nobody_elses_alert(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    service.answers = {"admin": Answer(Outcome.GONE, 410), "sharer": Answer(Outcome.GONE, 404)}
    await _sent(await _gsend(client, family.host, family.group, "One"))
    assert set(await _told(db_session_factory, service)) == {"co_host", "invited", "admin", "sharer", "excluded"}
    async with db_session_factory() as db:
        kept = set(await db.scalars(text("SELECT right(address, 7) FROM alert_devices")))
    assert not {"d/admin", "/sharer"} & kept and len(kept) == 5
    assert (await client.get("/me/alerts", headers=family.admin)).json()["device"]["on"] is False
    assert await _waiting(db_session_factory) == 0


async def test_a_service_that_names_a_wait_is_left_alone_that_long(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    for seat in ("invited", "co_host"):
        await _turn_on(client, getattr(family, seat), seat)
    service.answers = {"invited": Answer(Outcome.WAIT, 429, 300)}
    await _sent(await _gsend(client, family.host, family.group, "One"))
    assert set(await _told(db_session_factory, service)) == {"invited", "co_host"}
    service.answers = {}
    assert await _told(db_session_factory, service, timedelta(minutes=4)) == {}
    assert set(await _told(db_session_factory, service, timedelta(minutes=6))) == {"invited"}  # and once each
    assert await _waiting(db_session_factory) == 0


async def test_a_dead_service_is_tried_a_few_times_and_the_alert_is_let_go(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "invited")
    service.answers = {"invited": Answer(Outcome.FAILED)}
    await _sent(await _gsend(client, family.host, family.group, "One"))
    tries, after = 0, JUST
    for _ in range(200):
        tries += len(await _told(db_session_factory, service, after))
        if await _waiting(db_session_factory) == 0:
            break
        after += timedelta(seconds=16)
    assert tries == 4 and timedelta(minutes=10) < after < timedelta(minutes=13)
    # The next is tried once, until one is taken; then it is as it was.
    await _sent(await _gsend(client, family.host, family.group, "Two"))
    assert set(await _told(db_session_factory, service, after)) == {"invited"}
    assert await _waiting(db_session_factory) == 0
    service.answers = {}
    await _sent(await _gsend(client, family.host, family.group, "Three"))
    assert set(await _told(db_session_factory, service, after)) == {"invited"}
    async with db_session_factory() as db:
        assert (await db.execute(text("SELECT failures, retry_at FROM alert_devices"))).one() == (0, None)


# --- the act never fails for it, and nothing outlives its day --------------------------------------------------


@pytest.mark.parametrize("broken", ["the queue", "the database's word"])
async def test_the_act_stands_when_the_event_cant_be_kept(
    client, capsys, db_session_factory, on, service, monkeypatch, caplog, broken
):
    caplog.set_level(logging.DEBUG)
    family = await _home(client, capsys, db_session_factory)
    await _turn_on(client, family.invited, "invited")

    def refuse(*_):
        if broken == "the queue":
            raise SQLAlchemyError("the gathering is Christmas Eve")
        return text("SELECT 1 / 0 WHERE CAST(:kind AS text) IS NOT NULL")  # the savepoint is what is undone

    monkeypatch.setattr(alert_events, "insert", refuse if broken == "the queue" else lambda _: _Bad())
    caplog.clear()
    sent = await _sent(await _xsend(client, family.host, family.open, "Said all the same"))
    waiting = await _create_in_group(client, family.host, family.group, title="Easter")
    assert waiting["title"] == "Easter"
    read = await client.get(f"/gatherings/{family.open}/chat", headers=family.invited)
    assert [item["id"] for item in read.json()["items"]] == [sent["id"]]
    assert await _waiting(db_session_factory) == 0 and await _told(db_session_factory, service) == {}
    assert caplog.text.count("an alert was not kept (") == 2
    for word in ("Said all", "Christmas", "Easter"):
        assert not any(word in r.getMessage() for r in caplog.records if r.name == "covey-keep.alerts")


class _Bad:
    def values(self, **_):
        return text("SELECT 1 / 0")


async def test_an_act_undone_tells_nobody_and_off_keeps_nothing(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "invited")
    async with db_session_factory() as db:
        await alert_events.members_invited(db, UUID(family.container))
        assert await db.scalar(select(AlertEvent.id)) is not None
        await db.rollback()
    assert await _waiting(db_session_factory) == 0
    alert_events.turn(False)
    await _sent(await _gsend(client, family.host, family.group, "Alerts are off here"))
    assert await _waiting(db_session_factory) == 0


async def test_nothing_waits_longer_than_a_day(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "invited")
    await _sent(await _gsend(client, family.host, family.group, "One"))
    async with db_session_factory() as db:
        now = await db.scalar(text("SELECT clock_timestamp()"))
    await alerts.clear(db_session_factory, now + timedelta(hours=23))
    assert await _waiting(db_session_factory) == 1
    await alerts.clear(db_session_factory, now + timedelta(hours=24, minutes=1))
    assert await _waiting(db_session_factory) == 0


async def test_a_device_turned_on_since_is_not_told_of_what_came_before(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "phone")
    await _sent(await _gsend(client, family.host, family.group, "One"))
    tablet = await _signed_in_headers(client, capsys, INVITED)
    await _turn_on(client, tablet, "tablet", words=True)
    await _sent(await _gsend(client, family.host, family.group, "Two"))
    heard = await _told(db_session_factory, service)
    assert {name: body for name, (_, body) in heard.items()} == {"phone": "2 new messages", "tablet": "member: Two"}


async def test_a_pass_that_fails_says_what_kind_and_the_loop_looks_again(monkeypatch, caplog):
    """The loop itself: nothing here ends it, and a failure's words, which can
    carry an address, are never said."""
    passes = []

    async def look(factory, carry, now=None):
        passes.append(1)
        if len(passes) == 1:
            raise RuntimeError("https://fcm.googleapis.com/fcm/send/a-device")

    async def tidy(factory, now=None):
        pass

    monkeypatch.setattr(alerts, "tell_everyone", look)
    monkeypatch.setattr(alerts, "clear", tidy)
    monkeypatch.setattr(alerts, "EVERY", 0.01)
    monkeypatch.setattr(alerts, "AFTER_A_FAILURE", 0.01)
    task = asyncio.create_task(alerts.serve(None, push.new_pair()[1]))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if len(passes) >= 3:
            break
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert len(passes) >= 3
    assert "alerts: a pass failed (RuntimeError)" in caplog.text and "a-device" not in caplog.text



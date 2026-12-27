"""Telling people (CK-119; decisions/2026-12-26-alerts.md). WORKER-ONLY: a loop of
its own beside the photo work (app/worker.py), so a queue of photos never
holds an alert.

THE RULE EVERYTHING HERE SERVES: no alert reaches anyone who couldn't see the
thing in the app, and a gathering kept a surprise from someone is never named.
An alert lands on a locked phone that other people can see, and can't be taken
back. So nothing about WHO is ever written down beforehand. An event says what
happened (services/alert_events.py); who hears of it is asked here, one person
at a time, at the moment of sending, in one snapshot of the database, by the
rules the API itself asks: what is new to them (services/chat_news.py), who is
let into a gathering and whether it is hidden (services/chat_timeline.py), who
sees a photo and who runs a group (services/audience.py). There is no copy of
any of them here, and a member a gathering is hidden from is reached by none
of them for it.

A HIDDEN GATHERING's alert is `CoveyKeep` and `You have something new`,
whatever happened there and whatever the device chose. Hidden is asked in that
same snapshot.

WHAT IS TOLD TOGETHER. A UNIT is what one alert can speak of: the messages
waiting in one chat, one person's photos in one gathering, or one invitation
or request. For each device a unit is settled, by being sent or by there being
nothing to send, or it waits:

- a message is told of ten seconds on, with any written since, and only if one
  that old is still new to them: someone with the chat open hears nothing;
- photos a minute after the person's last and at most five after their first;
- after an alert from a place, its next waits until they have read as far as
  that one told of, or ten minutes (`AlertHold`);
- a service that did not take the last one is asked again, a few times.

NOTHING IS SAVED UP. A kind turned off, a chat muted, quiet hours: settled,
unsent. A device turned on since the event is not told of it.

ONE CLAIM, `FOR UPDATE SKIP LOCKED`, committed before anything is sent, so two
workers at a deploy never send one unit at once. It is renewed as the sending
goes on, and one a worker died with is taken up again after `STALE`: what that
worker had sent and not yet written down is the one thing that can be sent
twice.

NO ADDRESS, KEY, NAME OR WORD IS LOGGED, and a message's words are read here
and sealed and kept nowhere. One line a pass that did anything, counts alone.
"""

import asyncio
import json
import logging
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from types import SimpleNamespace
from typing import Awaitable, Callable, Optional, Sequence
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import delete, exists, func, not_, or_, select, true, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.brand import PRODUCT_NAME, SUPPORT_ADDRESS
from app.models import (
    AlertDevice,
    AlertEvent,
    AlertHold,
    AlertSettings,
    AlertSettled,
    ChatMute,
    Gathering,
    GatheringInvitation,
    Group,
    GroupJoinRequest,
    Media,
    Person,
    Post,
    Session,
)
from app.models.enums import AlertKind, GatheringType
from app.services import alert_events, push
from app.services.audience import administers_group, member_of
from app.services.chat_news import messages_new_to, photos_new_to
from app.services.chat_timeline import is_hidden, lets_in, photo_read_in_the_groups_chat, reached_there
from app.services.push import Answer, Outcome, Signer
from app.services.terms import TOS_VERSION, newest_acceptance

log = logging.getLogger("covey-keep.alerts")

# How often the loop looks, and how long after a pass that failed.
EVERY = 2.0
AFTER_A_FAILURE = 5.0
CLEAR_EVERY = 60.0
# Photos: at most this long after the batch's first, whoever is still adding.
PHOTO_LIMIT = timedelta(minutes=5)
# After an alert from a place, its next waits this long, or until it is read.
HOLD = timedelta(minutes=10)
# A unit that waits for a device is looked at again this soon.
LOOK_AGAIN = timedelta(seconds=15)
# Between tries at a service that didn't take one, and how many there are.
TRIES = (timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=8))
UNNAMED_WAIT = 60
# A claim this old is one a worker died with.
STALE = timedelta(minutes=2)
# Sends at once, in threads of the alerts' own: never the photo work's.
AT_ONCE = 8
# What a lock screen is given of a message, a place's name and a person's.
WORDS, PLACE, NAME = 120, 80, 60


# --- the words (the kickoff's, exactly) ------------------------------------------------


def cut(text: str, most: int) -> str:
    """One line of at most `most` characters, never cut inside one a person
    sees as one: an accent stays with its letter, a family, a flag and a skin
    tone with their emoji."""
    line = " ".join(text.split())
    if len(line) <= most:
        return line
    end = most - 1
    while end > 0 and _joined(line, end):
        end -= 1
    return line[:end].rstrip() + "…"


def _joined(line: str, at: int) -> bool:
    """Whether a cut before `line[at]` would part what is one character."""
    here, before = line[at], line[at - 1]
    if before == "\u200d" or here == "\u200d" or unicodedata.category(here).startswith("M"):
        return True
    if "\U0001f3fb" <= here <= "\U0001f3ff" or "\U000e0020" <= here <= "\U000e007f":
        return True
    if _regional(here) and _regional(before):
        # Flags are pairs: a cut may only fall between two whole ones.
        first = at
        while first > 0 and _regional(line[first - 1]):
            first -= 1
        return (at - first) % 2 == 1
    # A syllable written in its letters (Hangul's own).
    return "\u1160" <= here <= "\u11ff" and "\u1100" <= before <= "\u11ff"


def _regional(letter: str) -> bool:
    return "\U0001f1e6" <= letter <= "\U0001f1ff"


@dataclass(frozen=True)
class Said:
    """What an alert says and where it opens."""

    title: str
    body: str
    to: str


HIDDEN = (PRODUCT_NAME, "You have something new")


def of_messages(name: str, count: int, words: Optional[str]) -> str:
    who = cut(name, NAME)
    if words is None:
        return f"New message from {who}" if count == 1 else f"{count} new messages"
    said = f"{who}: {cut(words, WORDS)}"
    return said if count == 1 else f"{count} new messages. {said}"


def of_photos(name: str, count: int) -> str:
    return f"{cut(name, NAME)} added {'a photo' if count == 1 else f'{count} photos'}"


# --- quiet hours --------------------------------------------------------------------


def is_quiet(now: datetime, zone: Optional[str], start: Optional[time], end: Optional[time]) -> bool:
    """Whether the person's own clock is between the two, the first included
    and the last not. By the clock on their wall, so on the night it changes
    an hour of it is there twice, or not at all, as it is for them."""
    if start is None or end is None:
        return False
    try:
        here = now.astimezone(ZoneInfo(zone) if zone else timezone.utc)
    except (KeyError, ValueError, OSError):
        here = now.astimezone(timezone.utc)
    clock = here.time().replace(tzinfo=None)
    return start <= clock < end if start < end else clock >= start or clock < end


# --- one unit, claimed ----------------------------------------------------------------


@dataclass(frozen=True)
class _Event:
    id: UUID
    subject: UUID
    created_at: datetime
    due_at: datetime
    expires_at: datetime
    looked: int


@dataclass(frozen=True)
class _Unit:
    kind: AlertKind
    # The chat's gathering, or the request.
    place: UUID
    events: tuple[_Event, ...]

    @property
    def ids(self) -> list[UUID]:
        return [event.id for event in self.events]


_PLACE = func.coalesce(Post.gathering_id, Media.gathering_id, AlertEvent.gathering_id, AlertEvent.join_request_id)


def _events(*columns):
    return (
        select(*columns)
        .select_from(AlertEvent)
        .outerjoin(Post, Post.id == AlertEvent.post_id)
        .outerjoin(Media, Media.id == AlertEvent.media_id)
    )


async def _claim(db: AsyncSession, now: datetime) -> Optional[_Unit]:
    """The next unit, this worker's from this commit on; None when nothing is
    due. A unit that turns out not to be ready yet is put to its own time and
    the next is looked at."""
    fresh = AlertEvent.claimed_at > now - STALE
    free = or_(AlertEvent.claimed_at.is_(None), not_(fresh))
    while True:
        lead = (
            await db.execute(
                _events(AlertEvent.id, AlertEvent.kind, _PLACE.label("place"), Media.uploader_person_id.label("who"))
                .where(AlertEvent.due_at <= now, free)
                .order_by(AlertEvent.due_at, AlertEvent.id)
                .limit(1)
                .with_for_update(of=AlertEvent, skip_locked=True)
            )
        ).first()
        if lead is None:
            await db.rollback()
            return None
        taken = await db.scalar(_events(AlertEvent.id).where(_PLACE == lead.place, fresh).limit(1))
        if taken is not None:
            # Another worker is telling of this place now: after it.
            await _put_off(db, [lead.id], now + LOOK_AGAIN)
            continue
        together = [AlertEvent.id == lead.id]
        if lead.kind is AlertKind.MESSAGE:
            together = [Post.gathering_id == lead.place]
        elif lead.kind is AlertKind.PHOTO:
            together = [Media.gathering_id == lead.place, Media.uploader_person_id.is_not_distinct_from(lead.who)]
        subject = func.coalesce(AlertEvent.post_id, AlertEvent.media_id, AlertEvent.gathering_id, AlertEvent.join_request_id)
        rows = (
            await db.execute(
                _events(
                    AlertEvent.id,
                    subject.label("subject"),
                    AlertEvent.created_at,
                    AlertEvent.due_at,
                    AlertEvent.expires_at,
                    AlertEvent.looked,
                )
                .where(AlertEvent.kind == lead.kind, free, *together)
                .order_by(AlertEvent.created_at, AlertEvent.id)
                .with_for_update(of=AlertEvent, skip_locked=True)
            )
        ).all()
        events = [_Event(*row) for row in rows]
        if lead.kind is AlertKind.PHOTO:
            added = [event for event in events if event.looked == 0]
            if added:
                ripe = min(added[-1].created_at + alert_events.PHOTO_WAIT, added[0].created_at + PHOTO_LIMIT)
                if ripe > now:
                    # They are still adding. What was already told to some
                    # device, and waits for another, goes on without these.
                    await _put_off(db, [event.id for event in added], ripe)
                    events = [event for event in events if event.looked > 0]
        if not events:
            continue
        await db.execute(
            update(AlertEvent)
            .where(AlertEvent.id.in_([event.id for event in events]))
            .values(claimed_at=now, looked=AlertEvent.looked + 1)
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        return _Unit(lead.kind, lead.place, tuple(events))


async def _put_off(db: AsyncSession, ids: Sequence[UUID], until: datetime) -> None:
    await db.execute(
        update(AlertEvent)
        .where(AlertEvent.id.in_(ids))
        .values(due_at=until)
        .execution_options(synchronize_session=False)
    )
    await db.commit()


# --- who hears of it, and what ----------------------------------------------------------


@dataclass(frozen=True)
class _To:
    """One alert, for one device, with what it will have told of."""

    device_id: UUID
    address: str
    p256dh: str
    auth: str
    failures: int
    said: Said
    settles: tuple[UUID, ...]
    # Where the next from this place is held to: the newest it tells of.
    through: Optional[tuple[datetime, UUID]]


@dataclass
class _Plan:
    sends: list[_To] = field(default_factory=list)
    # (device, events) with nothing to send.
    settled: list[tuple[UUID, tuple[UUID, ...]]] = field(default_factory=list)
    # Events some device still waits for.
    waiting: set[UUID] = field(default_factory=set)


@dataclass(frozen=True)
class _Told:
    """What one person would be told of, now: the items new to them."""

    items: tuple[tuple[UUID, datetime], ...]
    title: str
    body: str
    body_with_words: str
    to: str


def _people(db: AsyncSession, now: datetime, unit: _Unit, *who):
    """Every device alerts are on for, of the people `who` names, beside what
    they chose: signed in still, the terms accepted, the account theirs."""
    return db.execute(
        select(
            AlertDevice.id,
            AlertDevice.address,
            AlertDevice.p256dh,
            AlertDevice.auth,
            AlertDevice.shows_words,
            AlertDevice.failures,
            AlertDevice.retry_at,
            AlertDevice.created_at,
            Person.id.label("person_id"),
            Person.account_id,
            Person.timezone,
            func.coalesce(AlertSettings.messages, true()).label("messages"),
            func.coalesce(AlertSettings.photos, true()).label("photos"),
            func.coalesce(AlertSettings.invitations, true()).label("invitations"),
            func.coalesce(AlertSettings.requests, true()).label("requests"),
            AlertSettings.quiet_from,
            AlertSettings.quiet_to,
            exists(
                select(ChatMute.person_id)
                .where(ChatMute.person_id == Person.id, ChatMute.gathering_id == unit.place)
                .correlate_except(ChatMute)
            ).label("muted"),
        )
        .select_from(AlertDevice)
        .join(Person, Person.id == AlertDevice.person_id)
        .join(Session, Session.id == AlertDevice.session_id)
        .outerjoin(AlertSettings, AlertSettings.person_id == Person.id)
        .where(
            Session.revoked_at.is_(None),
            Session.expires_at > now,
            Person.anonymized_at.is_(None),
            newest_acceptance() == TOS_VERSION,
            *who,
        )
        .order_by(Person.id, AlertDevice.id)
    )


CHOICE = {
    AlertKind.MESSAGE: "messages",
    AlertKind.PHOTO: "photos",
    AlertKind.INVITATION: "invitations",
    AlertKind.REQUEST: "requests",
    AlertKind.ADMITTED: "requests",
}


async def _decide(db: AsyncSession, now: datetime, unit: _Unit) -> _Plan:
    """In one snapshot: whether the place is hidden, who can see what there,
    and what they chose, all as they are at this instant."""
    await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    if unit.kind in (AlertKind.REQUEST, AlertKind.ADMITTED):
        devices, tell = await _about_a_request(db, now, unit)
    else:
        devices, tell = await _about_a_gathering(db, now, unit)
    plan = _Plan()
    if not devices:
        return plan
    ids = [device.id for device in devices]
    done: dict[UUID, set[UUID]] = {}
    for event_id, device_id in await db.execute(
        select(AlertSettled.event_id, AlertSettled.device_id).where(
            AlertSettled.event_id.in_(unit.ids), AlertSettled.device_id.in_(ids)
        )
    ):
        done.setdefault(device_id, set()).add(event_id)
    held = await _held(db, now, unit, ids)
    told: dict[UUID, Optional[_Told]] = {}
    for device in devices:
        mine = [
            event
            for event in unit.events
            if event.created_at > device.created_at and event.id not in done.get(device.id, ())
        ]
        due = [event for event in mine if event.due_at <= now or unit.kind is AlertKind.PHOTO]
        if not due:
            continue
        due_ids = tuple(event.id for event in due)
        if (
            not getattr(device, CHOICE[unit.kind])
            or device.muted
            or is_quiet(now, device.timezone, device.quiet_from, device.quiet_to)
        ):
            plan.settled.append((device.id, due_ids))
            continue
        # One person at a time, each asked only once whatever they carry.
        key = device.person_id
        if key not in told:
            told[key] = await tell(device)
        what = told[key]
        new = {} if what is None else dict(what.items)
        if not any(event.subject in new for event in due):
            plan.settled.append((device.id, due_ids))
            continue
        if device.id in held or (device.retry_at is not None and device.retry_at > now):
            plan.waiting.update(due_ids)
            continue
        assert what is not None
        telling = {event.subject for event in mine} & new.keys()
        if len(telling) != len(new):
            # Turned on after some of these: that device is told of the rest.
            what = await tell(device, telling)
            if what is None:
                plan.settled.append((device.id, due_ids))
                continue
        plan.sends.append(
            _To(
                device_id=device.id,
                address=device.address,
                p256dh=device.p256dh,
                auth=device.auth,
                failures=device.failures,
                said=Said(what.title, what.body_with_words if device.shows_words else what.body, what.to),
                settles=tuple(event.id for event in mine),
                through=_furthest(what.items) if unit.kind in (AlertKind.MESSAGE, AlertKind.PHOTO) else None,
            )
        )
    return plan


def _furthest(items: Sequence[tuple[UUID, datetime]]) -> tuple[datetime, UUID]:
    item_id, at = items[-1]
    return at, item_id


async def _held(db: AsyncSession, now: datetime, unit: _Unit, devices: Sequence[UUID]) -> set[UUID]:
    """The devices still told enough about this place: an alert from it less
    than ten minutes ago, and its person has not read that far, in its own
    chat or in the group's."""
    if unit.kind not in (AlertKind.MESSAGE, AlertKind.PHOTO):
        return set()
    read = or_(
        reached_there(AlertDevice.person_id, AlertHold.gathering_id, AlertHold.through_at, AlertHold.through_id),
        photo_read_in_the_groups_chat(Gathering, AlertDevice.person_id, AlertHold.through_at, AlertHold.through_id),
    )
    return set(
        await db.scalars(
            select(AlertHold.device_id)
            .join(AlertDevice, AlertDevice.id == AlertHold.device_id)
            .join(Gathering, Gathering.id == AlertHold.gathering_id)
            .where(
                AlertHold.gathering_id == unit.place,
                AlertHold.device_id.in_(devices),
                AlertHold.until > now,
                not_(read),
            )
        )
    )


def _reader(device):
    return SimpleNamespace(person=SimpleNamespace(id=device.person_id, account_id=device.account_id))


async def _about_a_gathering(db: AsyncSession, now: datetime, unit: _Unit):
    place = (
        await db.execute(
            select(
                Gathering.id,
                Gathering.title,
                Gathering.gathering_type,
                Gathering.owning_group_id,
                Group.name.label("group_name"),
                is_hidden(Gathering.id).label("hidden"),
            )
            .outerjoin(Group, Group.id == Gathering.owning_group_id)
            .where(Gathering.id == unit.place)
        )
    ).first()
    if place is None:
        return [], None
    the_groups_own = place.gathering_type == GatheringType.GROUP_MEDIA
    title = cut((place.group_name if the_groups_own else place.title) or "", PLACE)
    here = f"/groups/{place.owning_group_id}" if the_groups_own else f"/gatherings/{place.id}"

    def told(items, body: str, to: str, with_words: Optional[str] = None) -> _Told:
        said = HIDDEN if place.hidden else (title, body)
        words = with_words if with_words is not None and not place.hidden else said[1]
        return _Told(tuple(items), said[0], said[1], words, to)

    # Anyone who could be let in at all: who really is, the rules say below,
    # one person at a time.
    near = or_(
        exists(
            select(Gathering.id)
            .where(Gathering.id == place.id, lets_in(Gathering, Person.id, Person.account_id))
            .correlate_except(Gathering)
        ),
        member_of(Person.id, place.owning_group_id),
    )
    if unit.kind is AlertKind.INVITATION:
        (event,) = unit.events
        invited = (
            GatheringInvitation.gathering_id == place.id,
            # The rows its own transaction wrote, by its instant. One the
            # group's rule wrote names no inviter, so below it is nobody's.
            GatheringInvitation.created_at == event.created_at,
        )
        devices = (
            await _people(
                db,
                now,
                unit,
                exists(
                    select(GatheringInvitation.id)
                    .where(
                        *invited,
                        GatheringInvitation.person_id == Person.id,
                        GatheringInvitation.invited_by_person_id != Person.id,
                    )
                    .correlate_except(GatheringInvitation)
                ),
                member_of(Person.id, place.owning_group_id),
            )
        ).all()
        inviter = await db.scalar(
            select(Person.display_name)
            .join(GatheringInvitation, GatheringInvitation.invited_by_person_id == Person.id)
            .where(*invited)
            .limit(1)
        )

        async def of_an_invitation(device, only=None):
            return told([(event.subject, event.created_at)], f"{cut(inviter or '', NAME)} invited you", here)

        return devices, of_an_invitation

    devices = (await _people(db, now, unit, near)).all()
    subjects = [event.subject for event in unit.events]
    if unit.kind is AlertKind.MESSAGE:

        async def of_a_chat(device, only=None):
            ids = subjects if only is None else list(only)
            new = await messages_new_to(db, _reader(device), place.id, ids)
            if not new:
                return None
            newest = new[-1]
            return told(
                [(message.id, message.at) for message in new],
                of_messages(newest.name, len(new), None),
                f"{here}/chat?at={new[0].id}",
                of_messages(newest.name, len(new), newest.body),
            )

        return devices, of_a_chat

    published_by = dict(
        (await db.execute(select(Media.id, Media.published_by_person_id).where(Media.id.in_(subjects)))).tuples().all()
    )
    adder = await db.scalar(
        select(Person.display_name).join(Media, Media.uploader_person_id == Person.id).where(Media.id == subjects[0])
    )

    async def of_someones_photos(device, only=None):
        # Whoever let them be seen has just looked at them.
        ids = [
            one for one in subjects if published_by.get(one) != device.person_id and (only is None or one in only)
        ]
        new = await photos_new_to(db, _reader(device), now, place.id, ids) if ids else []
        return told(new, of_photos(adder or "", len(new)), f"{here}#photos") if new else None

    return devices, of_someones_photos


async def _about_a_request(db: AsyncSession, now: datetime, unit: _Unit):
    (event,) = unit.events
    asked = (
        await db.execute(
            select(
                GroupJoinRequest.person_id,
                GroupJoinRequest.decided_at,
                Group.id.label("group_id"),
                Group.name.label("group_name"),
                Person.display_name,
                Person.anonymized_at,
                member_of(GroupJoinRequest.person_id, Group.id).label("is_in"),
            )
            .join(Group, Group.id == GroupJoinRequest.group_id)
            .join(Person, Person.id == GroupJoinRequest.person_id)
            .where(GroupJoinRequest.id == unit.place)
        )
    ).first()
    if asked is None or asked.anonymized_at is not None:
        return [], None
    title = cut(asked.group_name, PLACE)
    if unit.kind is AlertKind.ADMITTED:
        if not asked.is_in:
            return [], None
        who = [Person.id == asked.person_id]
        body, to = "You're in", f"/groups/{asked.group_id}"
    else:
        if asked.decided_at is not None or asked.is_in:
            return [], None
        who = [
            Person.id != asked.person_id,
            exists(
                select(Group.id)
                .where(Group.id == asked.group_id, administers_group(Person.id))
                .correlate_except(Group)
            ),
        ]
        body, to = f"{cut(asked.display_name, NAME)} asked to join", f"/groups/{asked.group_id}/people"
    devices = (await _people(db, now, unit, *who)).all()
    the_one = _Told(((event.subject, event.created_at),), title, body, body, to)

    async def of_a_request(device, only=None):
        return the_one

    return devices, of_a_request


# --- the sending ------------------------------------------------------------------------

Carry = Callable[[_To, bytes, int, bool], Awaitable[Answer]]


@dataclass
class Pass:
    sent: int = 0
    gone: int = 0
    let_go: int = 0
    put_off: int = 0

    def __bool__(self) -> bool:
        return bool(self.sent or self.gone or self.let_go or self.put_off)


def _payload(unit: _Unit, to: _To) -> bytes:
    """What the app's service worker is given (public/alerts-sw.js), locked to
    the device before it leaves here. `of` is the place, so that opening one
    alert from it clears the others."""
    said = {
        "title": to.said.title,
        "body": to.said.body,
        "to": to.said.to,
        "tag": str(max(event.id for event in unit.events)),
        "of": str(unit.place),
    }
    return json.dumps(said, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


async def _settle(db: AsyncSession, device_id: UUID, events: Sequence[UUID]) -> None:
    """Asked of the rows as they are: a device signed out of, or a message
    swept, since is neither's foreign key to fail on."""
    await db.execute(
        pg_insert(AlertSettled)
        .from_select(
            ["event_id", "device_id"],
            select(AlertEvent.id, AlertDevice.id)
            .join(AlertDevice, AlertDevice.id == device_id)
            .where(AlertEvent.id.in_(events)),
        )
        .on_conflict_do_nothing()
    )


async def _write_down(db: AsyncSession, now: datetime, unit: _Unit, to: _To, answer: Answer, plan: _Plan, did: Pass):
    device = update(AlertDevice).where(AlertDevice.id == to.device_id).execution_options(synchronize_session=False)
    if answer.outcome is Outcome.SENT:
        did.sent += 1
        await _settle(db, to.device_id, to.settles)
        if to.failures:
            await db.execute(device.values(failures=0, retry_at=None))
        if to.through is not None:
            hold = {"through_at": to.through[0], "through_id": to.through[1], "until": now + HOLD}
            still_there = await db.scalar(select(AlertDevice.id).where(AlertDevice.id == to.device_id).with_for_update(read=True))
            if still_there is not None:
                await db.execute(
                    pg_insert(AlertHold)
                    .values(device_id=to.device_id, gathering_id=unit.place, **hold)
                    .on_conflict_do_update(index_elements=["device_id", "gathering_id"], set_=hold)
                )
    elif answer.outcome is Outcome.GONE:
        did.gone += 1
        # By its address too: one the app has sent again since is another.
        await db.execute(
            delete(AlertDevice)
            .where(AlertDevice.id == to.device_id, AlertDevice.address == to.address)
            .execution_options(synchronize_session=False)
        )
    elif answer.outcome is Outcome.WAIT:
        did.put_off += 1
        wait = min(max(answer.wait or UNNAMED_WAIT, 1), int(alert_events.KEPT.total_seconds()))
        await db.execute(device.values(retry_at=now + timedelta(seconds=wait)))
        plan.waiting.update(to.settles)
    elif to.failures < len(TRIES):
        did.put_off += 1
        await db.execute(device.values(failures=to.failures + 1, retry_at=now + TRIES[to.failures]))
        plan.waiting.update(to.settles)
    else:
        # Tried enough. The next alert is tried once, until one is taken.
        did.let_go += 1
        await _settle(db, to.device_id, to.settles)


async def _tell(factory: async_sessionmaker, unit: _Unit, now: datetime, carry: Carry, did: Pass) -> None:
    async with factory() as db:
        plan = await _decide(db, now, unit)
        await db.rollback()
    urgent = unit.kind is not AlertKind.PHOTO
    ttl = max(60, int((min(event.expires_at for event in unit.events) - now).total_seconds()))
    for start in range(0, len(plan.sends), AT_ONCE):
        some = plan.sends[start : start + AT_ONCE]
        answers = await asyncio.gather(*(carry(to, _payload(unit, to), ttl, urgent) for to in some))
        async with factory() as db:
            for to, answer in zip(some, answers):
                await _write_down(db, now, unit, to, answer, plan, did)
            await db.execute(
                update(AlertEvent)
                .where(AlertEvent.id.in_(unit.ids))
                .values(claimed_at=func.clock_timestamp())
                .execution_options(synchronize_session=False)
            )
            await db.commit()
    async with factory() as db:
        for device_id, events in plan.settled:
            await _settle(db, device_id, events)
        due = {event.id for event in unit.events if event.due_at <= now or unit.kind is AlertKind.PHOTO}
        await db.execute(
            delete(AlertEvent)
            .where(AlertEvent.id.in_(due - plan.waiting))
            .execution_options(synchronize_session=False)
        )
        mine = update(AlertEvent).values(claimed_at=None).execution_options(synchronize_session=False)
        await db.execute(mine.where(AlertEvent.id.in_(due & plan.waiting)).values(due_at=now + LOOK_AGAIN))
        await db.execute(mine.where(AlertEvent.id.in_(set(unit.ids) - due)))
        await db.commit()


async def tell_everyone(factory: async_sessionmaker, carry: Carry, now: Optional[datetime] = None) -> Pass:
    """Everything due, unit by unit. `now` is a test's; the clock is the
    database's, whose instants the events are written in."""
    did = Pass()
    while True:
        async with factory() as db:
            at = now or await db.scalar(select(func.clock_timestamp()))
            unit = await _claim(db, at)
        if unit is None:
            break
        await _tell(factory, unit, at, carry, did)
    if did:
        log.info(
            "alerts: %d sent, %d put off, %d let go, %d device(s) gone", did.sent, did.put_off, did.let_go, did.gone
        )
    return did


async def clear(factory: async_sessionmaker, now: Optional[datetime] = None) -> None:
    """What has nothing left to do: an event past its day, a hold past its
    minutes, and a device whose sign-in ran out or was ended elsewhere."""
    async with factory() as db:
        at = now or await db.scalar(select(func.clock_timestamp()))
        await alert_events.forget(db, at)
        await db.execute(delete(AlertHold).where(AlertHold.until <= at))
        over = select(Session.id).where(or_(Session.revoked_at.is_not(None), Session.expires_at <= at))
        await db.execute(
            delete(AlertDevice).where(AlertDevice.session_id.in_(over)).execution_options(synchronize_session=False)
        )
        await db.commit()


def by_push(private_key: str, pool: ThreadPoolExecutor) -> Carry:
    """The real carrying: a blocking POST in one of the alerts' own threads."""
    signer = Signer(private_key, f"mailto:{SUPPORT_ADDRESS}")

    async def carry(to: _To, payload: bytes, ttl: int, urgent: bool) -> Answer:
        return await asyncio.get_running_loop().run_in_executor(
            pool,
            lambda: push.send(to.address, to.p256dh, to.auth, payload, signer=signer, ttl=ttl, urgent=urgent),
        )

    return carry


async def serve(factory: async_sessionmaker, private_key: str) -> None:
    """The loop, for as long as the worker runs. Nothing that goes wrong here
    reaches the photo work, or stops the next look; its line names the kind of
    the failure alone, since a failure's own words can carry an address."""
    loop = asyncio.get_running_loop()
    with ThreadPoolExecutor(AT_ONCE, thread_name_prefix="alerts") as pool:
        carry, cleared = by_push(private_key, pool), None
        while True:
            pause = EVERY
            try:
                if cleared is None or loop.time() - cleared >= CLEAR_EVERY:
                    await clear(factory)
                    cleared = loop.time()
                await tell_everyone(factory, carry)
            except Exception as failure:  # noqa: BLE001 - the loop outlives any one of them
                log.error("alerts: a pass failed (%s); looking again", type(failure).__name__)
                pause = AFTER_A_FAILURE
            await asyncio.sleep(pause)

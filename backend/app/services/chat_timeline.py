"""A group's chat as its timeline (CK-117; decisions/2026-11-21-the-chat-who-
reads-it-and-what-it-keeps.md §14; decisions/2026-12-22-topics-and-the-photo-
calendar.md §1; database-schema decision 63): which PLACES of a group show in
its chat to one reader, which of them are hidden from someone, and what has
been read in one of the two chats and so in the other.

A PLACE is a chat with a door of its own that belongs to a group. Today a
gathering is the only kind; nothing here assumes there is no other, nor that
a hidden place ever stops being hidden.

ONE MESSAGE, TWO PLACES. A place's message is the same row in both chats. The
group's chat shows it only to a member who can read the place's own chat,
asked in the statement that reads the message (`readable_places`).

LEFT OUT MEANS NO TRACE. Everything here is asked for one reader's own places,
so a place they can't read is in no list, no number, no hash and no cursor of
theirs: their answers are what they would be if it did not exist.

HIDDEN: while anyone is left out of it (`hidden_places`). The row of someone
who has left the group still counts, because they may come back; a deleted
account's does not, because nobody can sign in as them. A message shows in
full only if its place was not hidden as it was sent (`posts.hidden_when_sent`)
and is not hidden now. A PHOTO keeps no stamp: it shows in full while its place
is hidden from nobody now.

THE STAMP is written by the send, in a statement AFTER it has taken a share
lock on the gathering's row (`hold_place`). Every act that hides a gathering
or shows it again takes that row FOR UPDATE first, or is the transaction that
makes the gathering, so the two take turns.

EVERY SUBQUERY HERE NAMES WHAT IS ITS OWN (`correlate_except`). Left to
itself, SQLAlchemy ties a subquery to the select just around it and no
further, so one asked two levels in would name `gatherings` afresh and answer
for ANY gathering: a hidden one would then change what everyone else is told.

The models and SQLAlchemy only; no logger.
"""

import hashlib
from types import SimpleNamespace
from typing import Iterable
from uuid import UUID

from sqlalchemy import ARRAY, Uuid, and_, any_, exists, false, func, literal, not_, or_, select, true, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import (
    ChatReadPosition,
    ChatTimeline,
    Gathering,
    GatheringCoHost,
    GatheringInvitation,
    GatheringMemberPlace,
    Membership,
    Person,
    Post,
)
from app.models.enums import GatheringType, MemberPlace, PostKind, PublicationState


# --- the doors, as SQL -------------------------------------------------------------


def lets_in(gathering, person_id, account_id):
    """The invited tier as ONE SQL criterion over `gathering` (the entity or
    an alias of it): its host, a co-host, or a person holding an invitation
    row — `api/gatherings.py::_in_invited_tier`, asked in a statement."""
    return or_(
        gathering.host_account_id == account_id,
        exists(
            select(GatheringCoHost.gathering_id)
            .where(GatheringCoHost.gathering_id == gathering.id, GatheringCoHost.account_id == account_id)
            .correlate_except(GatheringCoHost)
        ),
        exists(
            select(GatheringInvitation.id)
            .where(
                GatheringInvitation.gathering_id == gathering.id,
                GatheringInvitation.person_id == person_id,
            )
            .correlate_except(GatheringInvitation)
        ),
    )


def is_hidden(gathering_id):
    """Whether anyone is left out of the gathering, as SQL."""
    LeftOut, Them = aliased(GatheringMemberPlace), aliased(Person)
    return exists(
        select(LeftOut.gathering_id)
        .join(Them, Them.id == LeftOut.person_id)
        .where(
            LeftOut.gathering_id == gathering_id,
            LeftOut.place == MemberPlace.LEFT_OUT,
            Them.anonymized_at.is_(None),
        )
        .correlate_except(LeftOut, Them)
    )


def _ids(statement):
    """A select of ids as one array, worked out once for the statement it is in."""
    return func.array(statement.scalar_subquery(), type_=ARRAY(Uuid))


def _places_of(group_id: UUID, person_id: UUID, account_id: UUID):
    Here = aliased(Gathering)
    return Here, and_(
        Here.owning_group_id == group_id,
        Here.gathering_type != GatheringType.GROUP_MEDIA,
        lets_in(Here, person_id, account_id),
    )


def readable_places(group_id: UUID, person_id: UUID, account_id: UUID):
    """The ids of the group's places whose own chat this person can read now."""
    Here, readable = _places_of(group_id, person_id, account_id)
    return _ids(select(Here.id).where(readable))


def hidden_places(group_id: UUID):
    """The ids of the group's places hidden from someone now. For SQL alone:
    beside `readable_places`, or `_visible_media`, never in an answer."""
    Here = aliased(Gathering)
    return _ids(select(Here.id).where(Here.owning_group_id == group_id, is_hidden(Here.id)))


def places_in_sight(group_id: UUID, person_id: UUID, account_id: UUID):
    """The ids of the group's places whose photos its chat may show this
    person: hidden from nobody, or theirs to read. It widens nothing: beside
    `_visible_media`, never in place of it. One array for the statement, so
    `ix_media_gathering_id` finds the group's photos."""
    Here = aliased(Gathering)
    return _ids(
        select(Here.id).where(
            Here.owning_group_id == group_id,
            Here.gathering_type != GatheringType.GROUP_MEDIA,
            or_(not_(is_hidden(Here.id)), lets_in(Here, person_id, account_id)),
        )
    )


async def view_of(db: AsyncSession, group_id: UUID, person_id: UUID, account_id: UUID) -> str:
    """What the caller's reading of the timeline rests on, as one opaque
    word: their own readable places, and which of them are hidden. It moves
    when one is added, taken away, hidden or shown again, and an open chat is
    then read afresh. It says nothing of a place they can't read."""
    Here, readable = _places_of(group_id, person_id, account_id)
    rows = (
        await db.execute(select(Here.id, is_hidden(Here.id)).where(readable).order_by(Here.id))
    ).all()
    return digest(f"{place_id}{int(hidden)}" for place_id, hidden in rows)


def digest(parts: Iterable[str]) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


# --- what shows in full, and what was read there -------------------------------------


def in_full(gathering_id):
    """A place's message the group's chat shows in full to whoever can read
    it: live, written since the timeline began, its place hidden neither then
    nor now. NULL, a message from before, never is."""
    return and_(
        Post.kind == PostKind.MESSAGE,
        Post.publication_state == PublicationState.LIVE,
        Post.hidden_when_sent.is_(False),
        not_(is_hidden(gathering_id)),
    )


def one_gathering(gathering_id: UUID):
    """One gathering by its id, in place of an alias of it, for a query whose
    items are all its own: what is asked of it is looked up once."""
    It = aliased(Gathering)

    def its(column):
        return select(column).where(It.id == gathering_id).correlate_except(It).scalar_subquery()

    return SimpleNamespace(
        id=literal(gathering_id, Uuid), owning_group_id=its(It.owning_group_id), shown_again_at=its(It.shown_again_at)
    )


def reached(place, at, item_id):
    """At or before a reading place (`place`, a ChatReadPosition or an alias
    of it), in the one order an item stands in: its instant, then its id. A
    message's instant is `created_at` and a photo's `published_at`."""
    return tuple_(at, item_id) <= tuple_(place.through_created_at, place.through_post_id)


def reached_there(person_id: UUID, gathering_id, at, item_id):
    """At or before the person's reading place in the item's own chat."""
    There = aliased(ChatReadPosition)
    return exists(
        select(There.person_id)
        .where(There.person_id == person_id, There.gathering_id == gathering_id, reached(There, at, item_id))
        .correlate_except(There)
    )


def read_in_the_groups_chat(gathering, person_id: UUID):
    """`Post`, a message of `gathering`, was read by this person in the
    group's chat, where it shows in full."""
    return and_(
        in_full(gathering.id), _passed_in_the_groups_chat(gathering, person_id, Post.created_at, Post.id)
    )


def photo_read_in_the_groups_chat(gathering, person_id: UUID, at, photo_id):
    """The same of a photo of `gathering`, published `at` (CK-118)."""
    return and_(not_(is_hidden(gathering.id)), _passed_in_the_groups_chat(gathering, person_id, at, photo_id))


def _passed_in_the_groups_chat(gathering, person_id: UUID, at, item_id):
    """The person's place in the group's chat is past an item of `gathering`,
    and they could already read it as they passed. That last is three
    instants, since a reading place keeps no time of its own: the item came
    after they joined the group, after they were invited here (a host needs no
    invitation), and after the gathering was last shown again.

    Each instant is a subquery naming the gathering and never the item, so
    where `gathering` belongs to the query outside the items' (or is
    `one_gathering`), the database works it out once for them all and not once
    an item. False, never NULL, where they have no place there."""
    Container, Theirs, Invited = aliased(Gathering), aliased(ChatReadPosition), aliased(GatheringInvitation)

    def in_the_groups_chat(column):
        return (
            select(column)
            .select_from(Membership)
            .join(
                Container,
                and_(
                    Container.owning_group_id == Membership.group_id,
                    Container.gathering_type == GatheringType.GROUP_MEDIA,
                ),
            )
            .join(Theirs, and_(Theirs.gathering_id == Container.id, Theirs.person_id == person_id))
            .where(Membership.group_id == gathering.owning_group_id, Membership.person_id == person_id)
            .correlate_except(Membership, Container, Theirs)
            .scalar_subquery()
        )

    invited = (
        select(Invited.created_at)
        .where(Invited.gathering_id == gathering.id, Invited.person_id == person_id)
        .correlate_except(Invited)
        .scalar_subquery()
    )
    return and_(
        or_(gathering.shown_again_at.is_(None), gathering.shown_again_at <= at),
        func.coalesce(invited <= at, true()),
        func.coalesce(in_the_groups_chat(Membership.created_at) <= at, false()),
        func.coalesce(
            tuple_(at, item_id)
            <= tuple_(in_the_groups_chat(Theirs.through_created_at), in_the_groups_chat(Theirs.through_post_id)),
            false(),
        ),
    )


def among(column, ids):
    return column == any_(ids)


# --- the writers' half ------------------------------------------------------------------


async def hold_place(db: AsyncSession, gathering_id: UUID) -> None:
    """The gathering's row, held against its being hidden or shown again
    until this transaction ends. A share lock, so two sends never wait on
    each other."""
    await db.execute(select(Gathering.id).where(Gathering.id == gathering_id).with_for_update(read=True))


async def hidden_now(db: AsyncSession, gathering_id: UUID) -> bool:
    return bool(await db.scalar(select(is_hidden(gathering_id))))


async def note_shown_again(db: AsyncSession, gathering_id: UUID, was_hidden: bool) -> None:
    """After an act that may have shown a gathering again, under its row
    lock: if it was hidden and no longer is, when. Never commits."""
    if was_hidden:
        await db.execute(
            update(Gathering)
            .where(Gathering.id == gathering_id, not_(is_hidden(Gathering.id)))
            .values(shown_again_at=func.clock_timestamp())
            .execution_options(synchronize_session=False)
        )


async def note_shown_again_by_leaving(db: AsyncSession, person_id: UUID) -> None:
    """The same where the last person a gathering was hidden from has deleted
    their account, called after the anonymization. Never commits."""
    theirs = select(GatheringMemberPlace.gathering_id).where(
        GatheringMemberPlace.person_id == person_id, GatheringMemberPlace.place == MemberPlace.LEFT_OUT
    )
    await db.execute(
        update(Gathering)
        .where(Gathering.id.in_(theirs), not_(is_hidden(Gathering.id)))
        .values(shown_again_at=func.clock_timestamp())
        .execution_options(synchronize_session=False)
    )


def timeline_began():
    """The moment the timeline went live, as SQL: photos from before it stay
    on their gathering's page. No row reads as NULL, and nothing is after
    NULL, so a missing row shows no photo at all."""
    return select(ChatTimeline.starts_at).scalar_subquery()

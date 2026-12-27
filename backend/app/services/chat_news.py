"""What is NEW to one reader (CK-104, CK-117, CK-118; its own module since
CK-119): a message and a photo, in a group's chat and in a gathering's.

ONE DEFINITION, TWO ASKERS. The API asks it for the dots, for where a chat
opens and for the counts (api/chat.py, api/chat_photos.py); the worker asks it
of the very items an alert is waiting to tell of, for one person at a time, at
the moment it sends (services/alerts.py). What alerts is what is new, so the
words of the rule are here once and neither asker has a copy.

A MESSAGE is new: live, somebody else's, past the reader's place in the chat,
in a group's chat from the instant they joined, and in a gathering's not
already read in its group's. A PHOTO is new by the same rules, and only where
`visible_media` shows it to them (services/audience.py). Whose chat it is for
them to open is the asker's to ask, except in the two functions at the end,
which ask it themselves.

The models and SQLAlchemy only; no logger.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence
from uuid import UUID

from sqlalchemy import and_, exists, func, not_, or_, select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import ChatReadPosition, Gathering, Media, MediaStatus, Membership, Person, Post, PublicationState
from app.models.enums import GatheringType, PostKind
from app.services.audience import Reader, visible_media
from app.services.chat_timeline import (
    is_hidden,
    lets_in,
    photo_read_in_the_groups_chat,
    reached,
    reached_there,
    read_in_the_groups_chat,
    timeline_began,
)

# --- a message


def since_joining():
    """What can be new to a member, as SQL beside `Membership`: from the
    instant they joined, whether the past is open or not."""
    return Post.created_at >= Membership.created_at


def can_be_unread(me: UUID):
    """What can be unread at all: a live message somebody else wrote. A line
    the chat wrote never is, nor a held message, for the people who run the
    place too."""
    return and_(
        Post.kind == PostKind.MESSAGE,
        Post.publication_state == PublicationState.LIVE,
        Post.author_person_id.is_distinct_from(me),
    )


def past_position():
    """Past the caller's own place in a chat, in the read's own order, or
    they have none yet; beside an outer join to that place."""
    return or_(ChatReadPosition.person_id.is_(None), not_(reached(ChatReadPosition, Post.created_at, Post.id)))


def message_new_in_a_group(me: UUID):
    """`Post`, of a group's own chat, is new to a member, beside their
    `Membership` and their place there (outer-joined)."""
    return and_(since_joining(), can_be_unread(me), past_position())


def message_new_in_a_gathering(me: UUID, gathering):
    """`Post`, of `gathering`'s chat, is new to someone who can read it,
    beside their place there (outer-joined)."""
    return and_(can_be_unread(me), past_position(), not_(read_in_the_groups_chat(gathering, me)))


# --- a photo


def published(reader: Reader, now: datetime):
    """Every photo a chat may show this reader at all, over `Media` joined to
    its `Gathering`, and never without it."""
    return and_(
        Media.status == MediaStatus.READY,
        Media.publication_state == PublicationState.LIVE,
        Media.published_at >= timeline_began(),
        visible_media(reader, now),
    )


def someone_elses(me: UUID):
    return Media.uploader_person_id.is_distinct_from(me)


def read_there(me: UUID):
    """At or before the reader's place in the photo's own chat."""
    return reached_there(me, Media.gathering_id, Media.published_at, Media.id)


def unpassed(at=Media.published_at, photo_id=Media.id):
    """Past the reader's place in the chat being asked about, or they have
    none; beside an outer join to that place."""
    return or_(ChatReadPosition.person_id.is_(None), not_(reached(ChatReadPosition, at, photo_id)))


def photo_new_in_the_group(reader: Reader, now: datetime):
    """`Media`, of `Gathering`, is new to the reader in its group's chat,
    beside their `Membership` and their place there (outer-joined)."""
    return and_(
        Gathering.owning_group_id == Membership.group_id,
        Media.published_at >= Membership.created_at,
        unpassed(),
        someone_elses(reader.person.id),
        published(reader, now),
        not_(is_hidden(Gathering.id)),
        not_(read_there(reader.person.id)),
    )


def photo_new_in_the_gathering(reader: Reader, now: datetime, gathering):
    """`Media`, of `Gathering`, is new to the reader in its own chat, beside
    `gathering` (an alias, whose reading instants are then one lookup for all
    its photos, or `Gathering` itself) and their place there (outer-joined)."""
    return and_(
        Gathering.id == gathering.id,
        unpassed(),
        someone_elses(reader.person.id),
        published(reader, now),
        not_(photo_read_in_the_groups_chat(gathering, reader.person.id, Media.published_at, Media.id)),
    )


def _some_photo(*criteria):
    """Whether there is one, inside another statement: `media` and
    `gatherings` are its own, and everything else it names is not."""
    return exists(
        select(Media.id)
        .join(Gathering, Gathering.id == Media.gathering_id)
        .where(*criteria)
        .correlate_except(Media, Gathering)
    )


def something_new_in_the_group(reader: Reader, now: datetime):
    """A photo new to the reader in a group's chat, as SQL beside their
    `Membership` and their place there (outer-joined)."""
    return _some_photo(photo_new_in_the_group(reader, now))


def something_new_in_the_gathering(reader: Reader, now: datetime, gathering):
    """A photo new to the reader in a gathering's own chat, as SQL beside
    `gathering`, an ALIAS, and their place there (outer-joined). Who may open
    that chat is the caller's to ask."""
    return _some_photo(photo_new_in_the_gathering(reader, now, gathering))


# --- these items, for this one person (CK-119)


@dataclass(frozen=True)
class NewMessage:
    id: UUID
    at: datetime
    body: str
    name: str


def _my_place(me: UUID, gathering_id):
    return and_(ChatReadPosition.person_id == me, ChatReadPosition.gathering_id == gathering_id)


async def messages_new_to(
    db: AsyncSession, reader: Reader, gathering_id: UUID, ids: Sequence[UUID]
) -> list[NewMessage]:
    """Which of these messages of one chat are new to this person now, oldest
    first. Both doors are asked here: a group's chat (its container) by their
    membership, a gathering's by the invited tier. Nobody who can't read the
    chat has any."""
    me = reader.person.id
    columns = (Post.id, Post.created_at, Post.body, func.coalesce(Person.display_name, "").label("name"))
    in_the_group = (
        select(*columns)
        .join(Person, Person.id == Post.author_person_id)
        .join(Gathering, Gathering.id == Post.gathering_id)
        .join(Membership, and_(Membership.group_id == Gathering.owning_group_id, Membership.person_id == me))
        .outerjoin(ChatReadPosition, _my_place(me, Gathering.id))
        .where(
            Post.id.in_(ids),
            Gathering.id == gathering_id,
            Gathering.gathering_type == GatheringType.GROUP_MEDIA,
            message_new_in_a_group(me),
        )
    )
    in_the_gathering = (
        select(*columns)
        .join(Person, Person.id == Post.author_person_id)
        .join(Gathering, Gathering.id == Post.gathering_id)
        .outerjoin(ChatReadPosition, _my_place(me, Gathering.id))
        .where(
            Post.id.in_(ids),
            Gathering.id == gathering_id,
            Gathering.gathering_type != GatheringType.GROUP_MEDIA,
            lets_in(Gathering, me, reader.person.account_id),
            message_new_in_a_gathering(me, Gathering),
        )
    )
    found = union(in_the_group, in_the_gathering).subquery()
    rows = (await db.execute(select(found).order_by(found.c.created_at, found.c.id))).all()
    return [NewMessage(id=row.id, at=row.created_at, body=row.body, name=row.name) for row in rows]


async def photos_new_to(
    db: AsyncSession, reader: Reader, now: datetime, gathering_id: UUID, ids: Sequence[UUID]
) -> list[tuple[UUID, datetime]]:
    """Which of these photos of one gathering are new to this person now, in
    its own chat or in its group's, oldest first: each one's id and instant.
    Someone who only sees the photos has them through the group's chat alone,
    and a hidden gathering's are new to the people in it alone."""
    me = reader.person.id
    Container = aliased(Gathering, name="container")
    columns = (Media.id, Media.published_at)
    these = and_(Media.id.in_(ids), Media.gathering_id == gathering_id)
    in_the_gathering = (
        select(*columns)
        .join(Gathering, Gathering.id == Media.gathering_id)
        .outerjoin(ChatReadPosition, _my_place(me, Gathering.id))
        .where(
            these,
            lets_in(Gathering, me, reader.person.account_id),
            photo_new_in_the_gathering(reader, now, Gathering),
        )
    )
    in_the_group = (
        select(*columns)
        .join(Gathering, Gathering.id == Media.gathering_id)
        .join(Membership, and_(Membership.group_id == Gathering.owning_group_id, Membership.person_id == me))
        .join(
            Container,
            and_(
                Container.owning_group_id == Membership.group_id,
                Container.gathering_type == GatheringType.GROUP_MEDIA,
            ),
        )
        .outerjoin(ChatReadPosition, _my_place(me, Container.id))
        .where(these, photo_new_in_the_group(reader, now))
    )
    found = union(in_the_gathering, in_the_group).subquery()
    rows = (await db.execute(select(found).order_by(found.c.published_at, found.c.id))).all()
    return [(row.id, row.published_at) for row in rows]

"""The photos beside a chat's messages (CK-117, CK-118; decisions/2026-11-21-
the-chat-who-reads-it-and-what-it-keeps.md §8, §14): in a group's chat the
photos of every place of the group the reader can see photos of, and in a
gathering's its own.

NOT POSTS. A photo is never in the messages' page, cursor or count. The client
reads them by RANGE (`photo_entries`) beside the messages it holds, and takes
the answer whole in place of what it held; a check's `photos` (`photos_word`)
says when to ask again.

ONE ENTRY A RUN: one person's photos added to one place with no gap over
RUN_GAP and NOTHING ELSE THE READER IS SHOWN between them, however long the
run. It stands at its FIRST photo's `published_at` and grows where it stands,
so an entry never moves as photos join it; and a photo that joins it is never
new and above something already read, because nothing stands between the two.
WHAT CUTS A RUN IS WHAT THIS READER IS SHOWN and nothing more: a run cut by
the message of a gathering they are left out of would tell them there was one.
Its runs are worked out over everything the reader is shown before the range
is taken, so where a range begins never cuts one in two.

A PHOTO IS NEW (CK-118) as a message is: someone else's, shown to this reader
in full in this chat (`_in_sight`), past their reading place by its own
`published_at` and id, and in a group's chat from the instant they joined. It
is read once for both chats, by the messages' own rule
(services/chat_timeline.py). Their own never is, nor one waiting, binned,
failed or destroyed; one put back stands where it stood, so it is not new
again to someone who had passed it. `news_of` is what opening a chat asks,
`something_new_in_the_group` and `_in_the_gathering` what the dots do, and
`place_of` where a mark through a photo stands: each behind the same criteria.

WHO SEES A PHOTO is `_visible_media`, unchanged, ANDed with `ready` and `live`
in the same WHERE and never beside it, from the moment the timeline began, and
in a group's chat inside the reader's window. A waiting, binned, failed or
destroyed photo is in no run.

A HIDDEN PLACE'S PHOTOS, in the group's chat, are a LINK as its messages are:
where, when and whether any is new THERE, and never a picture, a photo's id, a
name or a number. It lights that gathering's chat and never the group's. It is
for the people who can read that place's own chat: a member who only sees the
photos of a gathering hidden from someone sees nothing of it here. Photos keep
no stamp of their own: once the gathering is shown again they stand in full,
as they do to the same people on its page.

No URL is in an answer: a picture's is minted one at a time, by
`GET /media/{id}/url`. No logger.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    Text,
    Uuid,
    and_,
    case,
    cast,
    exists,
    false,
    func,
    literal,
    not_,
    null,
    or_,
    select,
    true,
    union_all,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext
from app.api.media import _list_item, _tags_of_row, _visible_media
from app.models import ChatReadPosition, Gathering, Media, Membership, Person
from app.models.enums import MediaStatus, PublicationState
from app.services.chat_timeline import (
    among,
    digest,
    hidden_places,
    is_hidden,
    lets_in,
    one_gathering,
    photo_read_in_the_groups_chat,
    places_in_sight,
    reached,
    reached_there,
    timeline_began,
)

# Photos further apart than this are two runs.
RUN_GAP = timedelta(hours=1)
# The pictures an entry carries; the rest are its number.
PICTURES = 4
# The most entries one range answers, the newest of them.
MAX_ENTRIES = 300


def _published(ctx: AuthContext, now: datetime):
    """Every photo a chat may show this reader at all, over `Media` joined to
    its `Gathering`, and never without it."""
    return and_(
        Media.status == MediaStatus.READY,
        Media.publication_state == PublicationState.LIVE,
        Media.published_at >= timeline_began(),
        _visible_media(ctx, now),
    )


def _in_sight(
    ctx: AuthContext,
    now: datetime,
    *,
    gathering_id: Optional[UUID] = None,
    group_id: Optional[UUID] = None,
    reads_from: Optional[datetime] = None,
):
    """The photos this chat may show this reader, over `Media` joined to its
    `Gathering`."""
    criteria = [_published(ctx, now)]
    if group_id is None:
        criteria.append(Media.gathering_id == gathering_id)
    else:
        criteria.append(among(Media.gathering_id, places_in_sight(group_id, ctx.person.id, ctx.person.account_id)))
        if reads_from is not None:
            criteria.append(Media.published_at >= reads_from)
    return and_(*criteria)


def _in_full(whose: dict):
    """Shown as pictures and not as a link: in a group's chat, of a place
    hidden from nobody now."""
    group_id = whose.get("group_id")
    return true() if group_id is None else not_(among(Media.gathering_id, hidden_places(group_id)))


def _someone_elses(me: UUID):
    return Media.uploader_person_id.is_distinct_from(me)


def _read_there(me: UUID):
    """At or before the reader's place in the photo's own chat."""
    return reached_there(me, Media.gathering_id, Media.published_at, Media.id)


def _unpassed(at=Media.published_at, photo_id=Media.id):
    """Past the reader's place in the chat being asked about, or they have
    none; beside an outer join to that place."""
    return or_(ChatReadPosition.person_id.is_(None), not_(reached(ChatReadPosition, at, photo_id)))


def _some_photo(*criteria):
    """Whether there is one, inside another statement: `media` and
    `gatherings` are its own, and everything else it names is not."""
    return exists(
        select(Media.id)
        .join(Gathering, Gathering.id == Media.gathering_id)
        .where(*criteria)
        .correlate_except(Media, Gathering)
    )


def something_new_in_the_group(ctx: AuthContext, now: datetime):
    """A photo new to the reader in a group's chat, as SQL beside their
    `Membership` and their place there (outer-joined)."""
    return _some_photo(
        Gathering.owning_group_id == Membership.group_id,
        Media.published_at >= Membership.created_at,
        _unpassed(),
        _someone_elses(ctx.person.id),
        _published(ctx, now),
        not_(is_hidden(Gathering.id)),
        not_(_read_there(ctx.person.id)),
    )


def something_new_in_the_gathering(ctx: AuthContext, now: datetime, gathering):
    """A photo new to the reader in a gathering's own chat, as SQL beside
    `gathering`, an ALIAS, and their place there (outer-joined). Who may open
    that chat is the caller's to ask."""
    return _some_photo(
        Gathering.id == gathering.id,
        _unpassed(),
        _someone_elses(ctx.person.id),
        _published(ctx, now),
        # Of the ALIAS, whose reading instants are then one lookup for all its photos.
        not_(photo_read_in_the_groups_chat(gathering, ctx.person.id, Media.published_at, Media.id)),
    )


@dataclass(frozen=True)
class PhotoNews:
    """What the photos of a chat say as it is opened: where the first new one
    stands past the reader's place (None with none, or with no place yet),
    whether any is new at all, and the newest in sight, whoever's: with no
    author where it is a hidden gathering's, which is a link and names nobody."""

    first: Optional[tuple[datetime, UUID]]
    any_new: bool
    newest: Optional[dict]


async def news_of(
    db: AsyncSession,
    ctx: AuthContext,
    whose: dict,
    now: datetime,
    *,
    chat_id: UUID,
    since: Optional[datetime],
    read_in_the_group: bool,
) -> PhotoNews:
    """One statement. `chat_id` is the gathering whose reading place counts (a
    group's container), `since` the instant a member joined, before which
    nothing is new to them, and `read_in_the_group` whether this gathering's
    photos may have been read in its group's chat."""
    me = ctx.person.id
    shown = (
        select(
            Media.published_at.label("at"),
            Media.id,
            Media.gathering_id,
            func.coalesce(Person.display_name, Media.guest_name, "").label("name"),
            func.coalesce(Media.uploader_person_id == me, false()).label("is_self"),
            _in_full(whose).label("in_full"),
        )
        .select_from(Media)
        .join(Gathering, Gathering.id == Media.gathering_id)
        .outerjoin(Person, Person.id == Media.uploader_person_id)
        .where(_in_sight(ctx, now, **whose))
        .cte("shown")
    )
    at, photo_id = shown.c.at, shown.c.id
    if whose.get("group_id") is not None:
        read_elsewhere = reached_there(me, shown.c.gathering_id, at, photo_id)
    elif read_in_the_group:
        read_elsewhere = photo_read_in_the_groups_chat(one_gathering(chat_id), me, at, photo_id)
    else:
        read_elsewhere = false()
    first = (
        select(
            literal("first").label("which"),
            at,
            photo_id,
            shown.c.name,
            shown.c.is_self,
            shown.c.in_full,
            ChatReadPosition.person_id.is_not(None).label("placed"),
        )
        .select_from(shown)
        .outerjoin(
            ChatReadPosition, and_(ChatReadPosition.gathering_id == chat_id, ChatReadPosition.person_id == me)
        )
        .where(
            true() if since is None else at >= since,
            shown.c.in_full,
            not_(shown.c.is_self),
            _unpassed(at, photo_id),
            not_(read_elsewhere),
        )
        .order_by(at, photo_id)
        .limit(1)
    )
    newest = (
        select(literal("newest"), at, photo_id, shown.c.name, shown.c.is_self, shown.c.in_full, false())
        .order_by(at.desc(), photo_id.desc())
        .limit(1)
    )
    both = union_all(select(first.subquery()), select(newest.subquery()))
    found = {row.which: row for row in (await db.execute(both)).all()}
    first_row, newest_row = found.get("first"), found.get("newest")
    return PhotoNews(
        first=(first_row.at, first_row.id) if first_row is not None and first_row.placed else None,
        any_new=first_row is not None,
        newest=None
        if newest_row is None
        else {
            "at": newest_row.at,
            "author": {"display_name": newest_row.name, "is_self": newest_row.is_self}
            if newest_row.in_full
            else None,
        },
    )


async def place_of(
    db: AsyncSession, ctx: AuthContext, whose: dict, now: datetime, photo_id: UUID
) -> Optional[datetime]:
    """Where a photo this chat shows the reader in full now stands, or None:
    another gathering's, one waiting or binned, a hidden gathering's in the
    group's chat and an id that names nothing are all the same None."""
    return await db.scalar(
        select(Media.published_at)
        .join(Gathering, Gathering.id == Media.gathering_id)
        .where(Media.id == photo_id, _in_sight(ctx, now, **whose), _in_full(whose))
    )


async def photos_word(db: AsyncSession, ctx: AuthContext, whose: dict, now: datetime) -> str:
    """One opaque word over every photo in sight and when it was published:
    it moves when one arrives, leaves or comes back, wherever it stands."""
    each = func.hashtextextended(cast(Media.id, Text) + cast(Media.published_at, Text), 0)
    count, together = (
        await db.execute(
            select(func.count(), func.bit_xor(each))
            .select_from(Media)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(_in_sight(ctx, now, **whose))
        )
    ).one()
    return digest([str(count), str(together or 0)])


async def photo_entries(
    db: AsyncSession,
    ctx: AuthContext,
    whose: dict,
    now: datetime,
    from_: Optional[datetime],
    to: Optional[datetime],
    beside,
) -> dict:
    """The entries standing from `from_` to `to`, both included, oldest
    first, with the word they answer to, read first so it is never the newer
    of the two. Then two statements: the runs, and the pictures of those in
    full, behind the same criterion again. `beside` is the chat's own select
    of what else it shows this reader, each one's id and instant (`at`): what
    ends a run."""
    word = await photos_word(db, ctx, whose, now)
    in_group = whose.get("group_id") is not None
    in_sight = _in_sight(ctx, now, **whose)
    photos = (
        select(
            Media.id,
            Media.published_at,
            Media.gathering_id,
            Gathering.title,
            (among(Media.gathering_id, hidden_places(whose["group_id"])) if in_group else false()).label("hidden"),
            lets_in(Gathering, ctx.person.id, ctx.person.account_id).label("opens_chat"),
            func.coalesce(cast(Media.uploader_person_id, Text), Media.guest_name).label("who"),
            (
                and_(_someone_elses(ctx.person.id), not_(_read_there(ctx.person.id))) if in_group else false()
            ).label("new_there"),
        )
        .join(Gathering, Gathering.id == Media.gathering_id)
        .where(in_sight)
        .cte("photos")
    )
    # A hidden place's photos are one run whoever added them.
    whom = case((photos.c.hidden, null()), else_=photos.c.who)
    besides = beside.subquery("besides")
    # Everything this reader is shown, in the chat's one order. A photo goes
    # on with the run just before it, or begins one. A photo carries its own
    # columns through: joining them back by id is a scan a photo.
    standing = union_all(
        select(
            photos.c.id,
            photos.c.published_at.label("at"),
            photos.c.gathering_id,
            whom.label("whom"),
            photos.c.title,
            photos.c.hidden,
            photos.c.opens_chat,
            photos.c.new_there,
            true().label("photo"),
        ),
        select(
            besides.c.id,
            besides.c.at,
            null().cast(Uuid),
            null().cast(Text),
            null().cast(Text),
            false(),
            false(),
            false(),
            false(),
        ),
    ).cte("standing")
    in_order = (standing.c.at, standing.c.id)

    def just_before(column):
        return func.lag(column).over(order_by=in_order)

    goes_on = and_(
        just_before(standing.c.photo),
        just_before(standing.c.gathering_id) == standing.c.gathering_id,
        just_before(standing.c.whom).is_not_distinct_from(standing.c.whom),
        standing.c.at - just_before(standing.c.at) <= RUN_GAP,
    )
    begun = select(standing, case((goes_on, 0), else_=1).label("begins")).cte("begun")
    numbered = select(
        begun, func.sum(begun.c.begins).over(order_by=(begun.c.at, begun.c.id)).label("run")
    ).cte("numbered")
    at = func.min(numbered.c.at)
    per_run = (
        numbered.c.run,
        numbered.c.gathering_id,
        numbered.c.title,
        numbered.c.hidden,
        numbered.c.opens_chat,
    )
    statement = (
        select(
            *per_run,
            at.label("at"),
            func.max(numbered.c.at).label("until"),
            func.bool_or(numbered.c.new_there).label("new_there"),
            array_agg(aggregate_order_by(numbered.c.id, numbered.c.at, numbered.c.id)).label("ids"),
        )
        .where(numbered.c.photo)
        .group_by(*per_run)
    )
    if from_ is not None:
        statement = statement.having(at >= from_)
    if to is not None:
        statement = statement.having(at <= to)
    statement = statement.order_by(numbered.c.run.desc()).limit(MAX_ENTRIES)
    runs = list(reversed((await db.execute(statement)).all()))

    wanted = [photo_id for run in runs if not run.hidden for photo_id in run.ids[:PICTURES]]
    pictures = {}
    if wanted:
        rows = await db.execute(
            select(Media, Person.display_name, _tags_of_row())
            .join(Gathering, Gathering.id == Media.gathering_id)
            .outerjoin(Person, Person.id == Media.uploader_person_id)
            .where(in_sight, Media.id.in_(wanted))
        )
        pictures = {row.id: _list_item(row, name, tags, ctx) for row, name, tags in rows}

    entries = []
    for run in runs:
        named = {"id": str(run.gathering_id), "name": run.title} if in_group else None
        if run.hidden:
            entries.append(
                {
                    "id": f"{run.gathering_id}:{run.at.isoformat()}",
                    "kind": "photos_link",
                    "at": run.at,
                    "place": named,
                    # New in that gathering's own chat, as a message's link has it.
                    "new": run.new_there,
                }
            )
            continue
        shown = [pictures[photo_id] for photo_id in run.ids[:PICTURES] if photo_id in pictures]
        if not shown:
            continue  # every one left between the two statements
        entries.append(
            {
                "id": str(run.ids[0]),
                "kind": "photos",
                "at": run.at,
                # Its newest photo: how far reading this entry reads.
                "through": {"id": str(run.ids[-1]), "at": run.until},
                "place": named,
                # A member only shared with sees the photos and not the chat.
                "opens_chat": run.opens_chat,
                "author": {
                    "display_name": shown[0]["uploader_display_name"] or "",
                    "is_self": shown[0]["is_own"],
                },
                "count": len(run.ids),
                "photo_ids": [str(photo_id) for photo_id in run.ids],
                "photos": shown,
            }
        )
    return {"entries": entries, "photos": word}

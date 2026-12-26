"""The photos beside a chat's messages (CK-117; decisions/2026-11-21-the-chat-
who-reads-it-and-what-it-keeps.md §14): in a group's chat the photos of every
place of the group the reader can see photos of, and in a gathering's its own.

NOT POSTS. A photo is never in the messages' page, cursor, count or reading
place, and lights no dot. The client reads them by RANGE (`photo_entries`)
beside the messages it holds, and takes the answer whole in place of what it
held; a check's `photos` (`photos_word`) says when to ask again.

ONE ENTRY A RUN: one person's photos added to one place with no gap over
RUN_GAP, however long the run. It stands at its FIRST photo's `published_at`
and grows where it stands, so an entry never moves as photos join it. Its
runs are worked out over everything the reader can see before the range is
taken, so where a range begins never cuts one in two.

WHO SEES A PHOTO is `_visible_media`, unchanged, ANDed with `ready` and `live`
in the same WHERE and never beside it, from the moment the timeline began, and
in a group's chat inside the reader's window. A waiting, binned, failed or
destroyed photo is in no run.

A HIDDEN PLACE'S PHOTOS, in the group's chat, are a LINK as its messages are:
where and when, and never a picture, a photo's id, a name or a number. It is
for the people who can read that place's own chat: a member who only sees the
photos of a gathering hidden from someone sees nothing of it here. Photos keep
no stamp of their own: once the gathering is shown again they stand in full,
as they do to the same people on its page.

No URL is in an answer: a picture's is minted one at a time, by
`GET /media/{id}/url`. No logger.
"""

from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import Text, and_, case, cast, false, func, null, select
from sqlalchemy.dialects.postgresql import aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext
from app.api.media import _list_item, _tags_of_row, _visible_media
from app.models import Gathering, Media, Person
from app.models.enums import MediaStatus, PublicationState
from app.services.chat_timeline import among, digest, hidden_places, lets_in, places_in_sight, timeline_began

# Photos further apart than this are two runs.
RUN_GAP = timedelta(hours=1)
# The pictures an entry carries; the rest are its number.
PICTURES = 4
# The most entries one range answers, the newest of them.
MAX_ENTRIES = 300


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
    criteria = [
        Media.status == MediaStatus.READY,
        Media.publication_state == PublicationState.LIVE,
        Media.published_at >= timeline_began(),
        _visible_media(ctx, now),
    ]
    if group_id is None:
        criteria.append(Media.gathering_id == gathering_id)
    else:
        criteria.append(among(Media.gathering_id, places_in_sight(group_id, ctx.person.id, ctx.person.account_id)))
        if reads_from is not None:
            criteria.append(Media.published_at >= reads_from)
    return and_(*criteria)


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
) -> dict:
    """The entries standing from `from_` to `to`, both included, oldest
    first, with the word they answer to, read first so it is never the newer
    of the two. Then two statements: the runs, and the pictures of those in
    full, behind the same criterion again."""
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
        )
        .join(Gathering, Gathering.id == Media.gathering_id)
        .where(in_sight)
        .cte("photos")
    )
    # A hidden place's photos are one run whoever added them.
    whom = case((photos.c.hidden, null()), else_=photos.c.who)
    before = func.lag(photos.c.published_at).over(
        partition_by=(photos.c.gathering_id, whom), order_by=(photos.c.published_at, photos.c.id)
    )
    begun = select(
        photos,
        whom.label("whom"),
        case((photos.c.published_at - before <= RUN_GAP, 0), else_=1).label("begins"),
    ).cte("begun")
    numbered = select(
        begun,
        func.sum(begun.c.begins)
        .over(partition_by=(begun.c.gathering_id, begun.c.whom), order_by=(begun.c.published_at, begun.c.id))
        .label("run"),
    ).cte("numbered")
    at = func.min(numbered.c.published_at)
    per_run = (
        numbered.c.gathering_id,
        numbered.c.title,
        numbered.c.hidden,
        numbered.c.opens_chat,
        numbered.c.whom,
        numbered.c.run,
    )
    statement = select(
        *per_run,
        at.label("at"),
        array_agg(aggregate_order_by(numbered.c.id, numbered.c.published_at, numbered.c.id)).label("ids"),
    ).group_by(*per_run)
    if from_ is not None:
        statement = statement.having(at >= from_)
    if to is not None:
        statement = statement.having(at <= to)
    statement = statement.order_by(at.desc(), numbered.c.gathering_id, numbered.c.whom).limit(MAX_ENTRIES)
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
                {"id": f"{run.gathering_id}:{run.at.isoformat()}", "kind": "photos_link", "at": run.at, "place": named}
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

"""Something happened that may be told of (CK-119; the alerts record §3).

ONE ROW, NAMING WHAT AND NEVER WHO, written in the act's own transaction just
before its commit: an act that is undone tells nobody, and one that stands is
waiting for the worker the moment it stands. Who hears of it is decided later,
by services/alerts.py, at the moment of sending.

IT NEVER FAILS THE ACT. What the act itself wrote is flushed first, so a
conflict of the act's own reaches the act's own backstop as it always did; the
row then goes in under a savepoint, and if it can't be written the savepoint is
undone, the act stands, and one line says the kind of the failure and nothing
else. That one line is why this module has a logger: the routes that call it
have none.

WHERE ALERTS ARE OFF no row is written. Each process says so once as it starts
(app/main.py, app/worker.py): a module both services import can ask neither
one's settings.

The models and SQLAlchemy only.
"""

import logging
from datetime import datetime, timedelta
from typing import Iterable, Optional
from uuid import UUID

from sqlalchemy import delete, func, insert, literal
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AlertEvent
from app.models.enums import AlertKind

log = logging.getLogger("covey-keep.alerts")

# How long a message waits, so that someone with the chat open has read it
# before anything is sent, and an act taken back at once was never told of.
WAIT = timedelta(seconds=10)
# A person's photos in one gathering are one alert: this long after the last.
PHOTO_WAIT = timedelta(minutes=1)
# Nothing waits longer than this, whatever became of it.
KEPT = timedelta(days=1)

_on = False


def turn(on: bool) -> None:
    global _on
    _on = on


def are_on() -> bool:
    return _on


async def _wait_to_tell(db: AsyncSession, kind: AlertKind, column: str, ids: Iterable[UUID]) -> None:
    rows = [{"kind": kind, column: one} for one in ids]
    if not _on or not rows:
        return
    await db.flush()
    try:
        async with db.begin_nested():
            # The transaction's own instant, the database's: an invitation's
            # event finds the rows written beside it by it.
            wait = PHOTO_WAIT if kind is AlertKind.PHOTO else WAIT
            await db.execute(
                insert(AlertEvent).values(due_at=func.now() + literal(wait), expires_at=func.now() + literal(KEPT)),
                rows,
            )
    except SQLAlchemyError as failure:
        log.error("an alert was not kept (%s); what it was for stands", type(failure).__name__)


async def message_written(db: AsyncSession, post_id: UUID) -> None:
    await _wait_to_tell(db, AlertKind.MESSAGE, "post_id", [post_id])


async def photos_published(db: AsyncSession, media_ids: Iterable[UUID]) -> None:
    await _wait_to_tell(db, AlertKind.PHOTO, "media_id", media_ids)


async def photo_taken_down(db: AsyncSession, media_id: UUID) -> None:
    """A photo put back later sends nothing, so what waited for it goes now."""
    await db.execute(delete(AlertEvent).where(AlertEvent.media_id == media_id))


async def members_invited(db: AsyncSession, gathering_id: UUID) -> None:
    """The invitations this transaction wrote to a group's gathering."""
    await _wait_to_tell(db, AlertKind.INVITATION, "gathering_id", [gathering_id])


async def asked_to_join(db: AsyncSession, join_request_id: UUID) -> None:
    await _wait_to_tell(db, AlertKind.REQUEST, "join_request_id", [join_request_id])


async def let_in(db: AsyncSession, join_request_id: UUID) -> None:
    await _wait_to_tell(db, AlertKind.ADMITTED, "join_request_id", [join_request_id])


async def forget(db: AsyncSession, now: Optional[datetime] = None) -> None:
    """Every waiting event, or those whose day is out."""
    statement = delete(AlertEvent)
    await db.execute(statement if now is None else statement.where(AlertEvent.expires_at <= now))

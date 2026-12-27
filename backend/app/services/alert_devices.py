"""The devices alerts are sent to, and what ends one (CK-119; the alerts record
§5; the row is models/alert.py's).

A DEVICE BELONGS TO THE SIGN-IN ON IT. Signing out ends it, and so does an
email change that signs the other devices out, in those acts' own transactions
(`end_devices`, api/auth.py); a session's row that is deleted takes it by
cascade; and a session that only ran out is never sent to again, since the
sender asks (services/alerts.py), and its device goes at the sender's next
clearing.

ONE ADDRESS, ONE PERSON. Turning alerts on moves the address here from whoever
had it: the same device under another person is theirs. Two at once for one
address take turns on a lock of that address, so neither meets the unique
constraint of the other.

NO LOGGER. The address and its keys are a credential: nothing here returns
them, and no error of the database's prints them (`hide_parameters`).
"""

from uuid import UUID

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AlertDevice, AlertSettings, ChatMute

# The most devices one person may have on. One more ends the one whose app
# has been away the longest.
DEVICES_A_PERSON = 10


async def _take_the_address(db: AsyncSession, session_id: UUID, address: str) -> None:
    """The address is this sign-in's to have: whoever writes it waits for
    whoever is writing it, and any other device holding it is ended."""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(address, 0))))
    await end_devices(db, AlertDevice.address == address, AlertDevice.session_id != session_id)


async def turn_on(
    db: AsyncSession, person_id: UUID, session_id: UUID, address: str, p256dh: str, auth: str
) -> None:
    """Alerts are on for this sign-in's device. Asked again, it stays as it
    was, its own choice about words included. Never commits."""
    await _take_the_address(db, session_id, address)
    given = {"address": address, "p256dh": p256dh, "auth": auth}
    await db.execute(
        pg_insert(AlertDevice)
        .values(person_id=person_id, session_id=session_id, **given)
        .on_conflict_do_update(
            index_elements=["session_id"],
            set_=given | {"failures": 0, "retry_at": None, "seen_at": func.now()},
        )
    )
    kept: Select = (
        select(AlertDevice.id)
        .where(AlertDevice.person_id == person_id)
        .order_by(AlertDevice.seen_at.desc(), AlertDevice.id)
        .limit(DEVICES_A_PERSON)
    )
    await end_devices(db, AlertDevice.person_id == person_id, AlertDevice.id.not_in(kept))


async def is_on(db: AsyncSession, session_id: UUID) -> bool:
    return await db.scalar(select(AlertDevice.id).where(AlertDevice.session_id == session_id)) is not None


async def change(db: AsyncSession, session_id: UUID, **values) -> None:
    """A device that is on: its own choice, or the address its browser has
    given it since. Never turns one on, and never commits."""
    if "address" in values:
        await _take_the_address(db, session_id, values["address"])
        values |= {"failures": 0, "retry_at": None}
    await db.execute(
        update(AlertDevice)
        .where(AlertDevice.session_id == session_id)
        .values(seen_at=func.now(), **values)
        .execution_options(synchronize_session=False)
    )


async def end_devices(db: AsyncSession, *which) -> None:
    """Never commits."""
    await db.execute(delete(AlertDevice).where(*which).execution_options(synchronize_session=False))


async def forget_alerts(db: AsyncSession, person_id: UUID) -> None:
    """An account is being deleted: everything of its alerts. Never commits."""
    await end_devices(db, AlertDevice.person_id == person_id)
    await db.execute(delete(AlertSettings).where(AlertSettings.person_id == person_id))
    await db.execute(delete(ChatMute).where(ChatMute.person_id == person_id))

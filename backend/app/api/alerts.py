"""Alerts: the caller's own devices, choices and muted chats (CK-119;
decisions/2026-12-26-alerts.md; migration 0047, database-schema decision 64).

THE SWITCH. Where ALERTS_MODE is off every route here is the 404 an unknown
path is, before anything else is asked (`_alerts_offered`, the Billing
router's own shape), `GET /auth/me` says `alerts_offered` false, and the app
shows nothing of alerts.

WHOSE. Every route is the caller's own, behind a session and the current
terms. A DEVICE is this sign-in's: no route names another. The four kinds and
the quiet hours follow the person to every device they have. A MUTE is one
chat's and nobody else can see it: no answer of any router says that anyone
has muted anything, but this one to its own person.

    GET    /me/alerts                      all of it
    PUT    /me/alerts/device               turn alerts on here
    PATCH  /me/alerts/device               a new address, or whether this
                                           device shows what messages say;
                                           409 `not_on` where alerts are off
    DELETE /me/alerts/device               turn them off here
    PATCH  /me/alerts                      the kinds and the quiet hours
    PUT    /groups/{id}/chat/mute          {"on"}: that chat alone
    PUT    /gatherings/{id}/chat/mute      {"on"}: that chat alone

THE ADDRESS A BROWSER GIVES is a URL our server will call, so it is held to
the push services' own hosts before it is kept (services/push.py). It is a
credential with its keys: IT IS IN NO ANSWER, no refusal repeats it
(app/refusals.py), and NOTHING HERE LOGS.

A chat's two doors are the Chat router's own, held as its reading place is
(`_hold_the_way_in`), so a mute never outlives its person's way in: the
group's members, and the gathering's invited tier. Someone who only sees a
gathering's photos has no chat there to mute; *Photos* is theirs to turn off.
"""

import re
from datetime import time
from typing import Annotated, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StrictBool, model_validator
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.chat import _gathering_place, _group_place, _hold_the_way_in, _Place
from app.api.deps import AuthContext, get_auth_context, get_db
from app.config import settings
from app.models import AlertDevice, AlertSettings, ChatMute, Gathering
from app.models.enums import GatheringType
from app.services import alert_devices
from app.services.push import MAX_ADDRESS, check_address, check_keys
from app.text import Text


def _alerts_offered() -> None:
    if not settings.alerts_offered:
        raise HTTPException(404, "Not Found")


router = APIRouter(tags=["alerts"], dependencies=[Depends(_alerts_offered)])

# The refusal's stable code: this sign-in has no device on.
NOT_ON = "not_on"

KINDS = ("messages", "photos", "invitations", "requests")

Address = Annotated[Text, Field(max_length=MAX_ADDRESS), AfterValidator(check_address)]
Key = Annotated[Text, Field(max_length=200)]


class _Subscription(BaseModel):
    """What a browser gives a page that asked for alerts. The three together:
    a key of one address opens nothing sent to another."""

    model_config = ConfigDict(extra="forbid")

    address: Address
    p256dh: Key
    auth: Key

    @model_validator(mode="after")
    def _keys_an_alert_can_be_locked_with(self) -> "_Subscription":
        self.p256dh, self.auth = check_keys(self.p256dh, self.auth)
        return self


class DevicePatch(BaseModel):
    """What is given changes, and nothing else does."""

    model_config = ConfigDict(extra="forbid")

    subscription: Optional[_Subscription] = None
    shows_words: Optional[StrictBool] = None

    @model_validator(mode="after")
    def _something_to_change(self) -> "DevicePatch":
        if self.subscription is None and self.shows_words is None:
            raise ValueError("nothing to change — provide subscription and/or shows_words")
        return self


def _on_the_clock(value: Any) -> time:
    """`HH:MM`, and no other spelling of a time."""
    if isinstance(value, str) and re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", value):
        return time(int(value[:2]), int(value[3:]))
    raise ValueError("a time of day is HH:MM, from 00:00 to 23:59")


Clock = Annotated[time, BeforeValidator(_on_the_clock)]


class QuietHours(BaseModel):
    """On the person's own clock. From ten at night to seven is one stretch,
    across midnight; from a time to itself is none, or all day, so it is
    neither."""

    model_config = ConfigDict(extra="forbid")

    start: Clock = Field(alias="from")
    end: Clock = Field(alias="to")

    @model_validator(mode="after")
    def _a_stretch(self) -> "QuietHours":
        if self.start == self.end:
            raise ValueError("quiet hours start and end at different times")
        return self


class ChoicesPatch(BaseModel):
    """What is given changes, and nothing else does; `quiet_hours` null is
    none."""

    model_config = ConfigDict(extra="forbid")

    messages: Optional[StrictBool] = None
    photos: Optional[StrictBool] = None
    invitations: Optional[StrictBool] = None
    requests: Optional[StrictBool] = None
    quiet_hours: Optional[QuietHours] = None

    @model_validator(mode="after")
    def _given(self) -> "ChoicesPatch":
        if not self.model_fields_set:
            raise ValueError("nothing to change")
        for kind in KINDS:
            if kind in self.model_fields_set and getattr(self, kind) is None:
                raise ValueError(f"{kind} is on or off")
        return self


class MuteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on: StrictBool


async def _choices(db: AsyncSession, person_id: UUID) -> dict:
    chosen = await db.get(AlertSettings, person_id, populate_existing=True)
    if chosen is None:
        return {kind: True for kind in KINDS} | {"quiet_hours": None}
    quiet = None
    if chosen.quiet_from is not None and chosen.quiet_to is not None:
        quiet = {"from": chosen.quiet_from.strftime("%H:%M"), "to": chosen.quiet_to.strftime("%H:%M")}
    return {kind: getattr(chosen, kind) for kind in KINDS} | {"quiet_hours": quiet}


async def _device(db: AsyncSession, ctx: AuthContext) -> dict:
    shows_words = await db.scalar(
        select(AlertDevice.shows_words).where(AlertDevice.session_id == ctx.session.id)
    )
    return {"on": shows_words is not None, "shows_words": bool(shows_words)}


@router.get("/me/alerts")
async def my_alerts(
    ctx: AuthContext = Depends(get_auth_context), db: AsyncSession = Depends(get_db)
) -> dict:
    """The deploy's public key, which a browser asks for as alerts are turned
    on; this device; the person's choices; and the chats they muted, a group's
    by the group's id. Where a device's address went is not said."""
    muted = (
        await db.execute(
            select(Gathering.id, Gathering.owning_group_id, Gathering.gathering_type)
            .join(ChatMute, ChatMute.gathering_id == Gathering.id)
            .where(ChatMute.person_id == ctx.person.id)
            .order_by(Gathering.id)
        )
    ).all()
    return {
        "public_key": settings.alerts_public_key,
        "device": await _device(db, ctx),
        **await _choices(db, ctx.person.id),
        "muted": {
            "groups": [str(m.owning_group_id) for m in muted if m.gathering_type == GatheringType.GROUP_MEDIA],
            "gatherings": [str(m.id) for m in muted if m.gathering_type != GatheringType.GROUP_MEDIA],
        },
    }


@router.put("/me/alerts/device")
async def turn_on_here(
    body: _Subscription,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """On, for this sign-in's device. The same device under another person is
    this one's now, and no longer theirs."""
    await alert_devices.turn_on(db, ctx.person.id, ctx.session.id, body.address, body.p256dh, body.auth)
    await db.commit()
    return await _device(db, ctx)


@router.patch("/me/alerts/device")
async def change_this_device(
    body: DevicePatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Never turns one on: an app left open where alerts were turned off, or
    ended, would otherwise bring them back by itself."""
    if not await alert_devices.is_on(db, ctx.session.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": NOT_ON, "message": "alerts are off on this device"},
        )
    values = {} if body.subscription is None else body.subscription.model_dump()
    if body.shows_words is not None:
        values["shows_words"] = body.shows_words
    await alert_devices.change(db, ctx.session.id, **values)
    await db.commit()
    return await _device(db, ctx)


@router.delete("/me/alerts/device", status_code=status.HTTP_204_NO_CONTENT)
async def turn_off_here(
    ctx: AuthContext = Depends(get_auth_context), db: AsyncSession = Depends(get_db)
) -> None:
    """Off, and its address gone. Already off is off."""
    await alert_devices.end_devices(db, AlertDevice.session_id == ctx.session.id)
    await db.commit()


@router.patch("/me/alerts")
async def choose(
    body: ChoicesPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    values: dict = {kind: getattr(body, kind) for kind in KINDS if kind in body.model_fields_set}
    if "quiet_hours" in body.model_fields_set:
        quiet = body.quiet_hours
        values["quiet_from"] = None if quiet is None else quiet.start
        values["quiet_to"] = None if quiet is None else quiet.end
    await db.execute(
        pg_insert(AlertSettings)
        .values(person_id=ctx.person.id, **values)
        .on_conflict_do_update(index_elements=["person_id"], set_=values)
    )
    await db.commit()
    return await _choices(db, ctx.person.id)


async def _mute(db: AsyncSession, ctx: AuthContext, place: _Place, on: bool) -> None:
    await _hold_the_way_in(db, ctx, place)
    if on:
        await db.execute(
            pg_insert(ChatMute)
            .values(person_id=ctx.person.id, gathering_id=place.gathering_id)
            .on_conflict_do_nothing()
        )
    else:
        await db.execute(
            delete(ChatMute).where(
                ChatMute.person_id == ctx.person.id, ChatMute.gathering_id == place.gathering_id
            )
        )
    await db.commit()


@router.put("/groups/{group_id}/chat/mute", status_code=status.HTTP_204_NO_CONTENT)
async def mute_a_groups_chat(
    group_id: UUID,
    body: MuteIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """The group's own chat alone. What is written in its gatherings still
    alerts, as theirs."""
    await _mute(db, ctx, await _group_place(db, ctx, group_id), body.on)


@router.put("/gatherings/{gathering_id}/chat/mute", status_code=status.HTTP_204_NO_CONTENT)
async def mute_a_gatherings_chat(
    gathering_id: UUID,
    body: MuteIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """That gathering's chat alone, its messages and the photos added to it."""
    await _mute(db, ctx, await _gathering_place(db, ctx, gathering_id), body.on)

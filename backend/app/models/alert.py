"""Alerts (CK-119, migration 0047; decisions/2026-12-26-alerts.md; database-schema
decision 64): the devices that asked for them, what each person chose, the
chats they muted, and what is waiting to be sent.

NOTHING HERE HOLDS WORDS. A waiting event names a message, a photo, a
gathering or a request by its id and nobody by name; who hears of it, what it
says and whether it may be said at all are worked out at the moment of sending
(services/alerts.py), from the rows the rest of the product reads."""

from datetime import datetime, time
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    Time,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_col, uuid_pk
from app.models.enums import ALERT_KIND, AlertKind


class AlertDevice(Base):
    """One device that asked for alerts, and the sign-in on it. `address` is a
    URL at its browser maker's push service, and whoever holds it with the two
    keys can send to the device: A CREDENTIAL, never logged and never in an
    answer. One a sign-in and one an address, so the same device under another
    person is theirs and no longer the last one's. It goes with the sign-in
    (signed out, revoked, expired, deleted), when alerts are turned off there,
    and when its service says the address is gone.

    `created_at` is when alerts were last turned on there by this person: what
    happened before is not sent to it. `shows_words` is the device's own
    choice, off until made. `failures` and `retry_at` are a service that did
    not take the last alert, and when to try again."""

    __tablename__ = "alert_devices"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    address: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # The device's public key and its shared secret, as the browser gave them
    # (base64url): what an alert is locked with, so only the device opens it.
    p256dh: Mapped[str] = mapped_column(Text, nullable=False)
    auth: Mapped[str] = mapped_column(Text, nullable=False)
    shows_words: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    failures: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    # When the app last sent its address: the oldest gives way at the cap.
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AlertSettings(Base):
    """What a person chose to hear about, on every device they have. No row is
    every kind on and no quiet hours. The hours are wall clock times in the
    person's own time zone, both or neither, and never the same two."""

    __tablename__ = "alert_settings"
    __table_args__ = (
        CheckConstraint("(quiet_from IS NULL) = (quiet_to IS NULL)", name="quiet_hours_both_or_neither"),
        CheckConstraint("quiet_from <> quiet_to", name="quiet_hours_differ"),
    )

    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), primary_key=True)
    messages: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    photos: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    invitations: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    requests: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    quiet_from: Mapped[Optional[time]] = mapped_column(Time(), nullable=True)
    quiet_to: Mapped[Optional[time]] = mapped_column(Time(), nullable=True)


class ChatMute(Base):
    """A chat a person muted: a gathering's, or a group's by its container.
    Their own and nobody else's: no answer carries another's. It goes when
    they can no longer read the chat, as their place in it does
    (services/chat_reading.py::end_chat_access)."""

    __tablename__ = "chat_mutes"

    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), primary_key=True)
    gathering_id: Mapped[UUID] = mapped_column(ForeignKey("gatherings.id"), primary_key=True)
    created_at: Mapped[datetime] = created_at_col()


class AlertEvent(Base):
    """Something that happened and may be told of: WHAT, by one id, and never
    who. Written in the act's own transaction, so an act that is undone tells
    nobody, and gone once every device it was for is settled, or a day after
    it was written whatever became of it.

    An `invitation` names the gathering, and means the invitation rows written
    in the same transaction, which share its instant (`created_at` is
    `now()`, the transaction's). A `photo` is one photo: a person's batch is
    put together at the sending."""

    __tablename__ = "alert_events"
    __table_args__ = (
        CheckConstraint(
            "(post_id IS NOT NULL) = (kind = 'message')"
            " AND (media_id IS NOT NULL) = (kind = 'photo')"
            " AND (gathering_id IS NOT NULL) = (kind = 'invitation')"
            " AND (join_request_id IS NOT NULL) = (kind IN ('request', 'admitted'))",
            name="names_its_one_subject",
        ),
        Index("ix_alert_events_due_at", "due_at"),
    )

    id: Mapped[UUID] = uuid_pk()
    kind: Mapped[AlertKind] = mapped_column(ALERT_KIND, nullable=False)
    post_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    media_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("media.id", ondelete="CASCADE"), nullable=True, index=True
    )
    gathering_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("gatherings.id"), nullable=True)
    join_request_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("group_join_requests.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = created_at_col()
    # When it may next be looked at, and how often it has been.
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    looked: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    # A worker has it now. An old claim is one a worker died with.
    claimed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class AlertSettled(Base):
    """One waiting event is done with for one device: sent there, or never to
    be. It only keeps an event that still waits for another device from being
    sent twice, and goes with either."""

    __tablename__ = "alert_settled"

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("alert_events.id", ondelete="CASCADE"), primary_key=True
    )
    device_id: Mapped[UUID] = mapped_column(
        ForeignKey("alert_devices.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class AlertHold(Base):
    """After an alert from a chat, the next one from it waits: until its person
    has read as far as that alert told of (`through_at`, `through_id`, a place
    in the chat's order), or `until`, ten minutes on, when the row goes."""

    __tablename__ = "alert_holds"

    device_id: Mapped[UUID] = mapped_column(
        ForeignKey("alert_devices.id", ondelete="CASCADE"), primary_key=True
    )
    gathering_id: Mapped[UUID] = mapped_column(ForeignKey("gatherings.id"), primary_key=True)
    through_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    through_id: Mapped[UUID] = mapped_column(nullable=False)
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

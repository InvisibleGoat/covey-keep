"""The invitations waiting for the signed-in person: look first, then join
(CK-119.1; CK-119.2, Steven's words of 2027-01-01: "rather than clicking the
link on an invite and being auto joined, they should instead be sent to the
group page with the invite sitting there - not accepted yet").

Every link into a group or a gathering ends on Groups, with a card for what
it was: an emailed invitation, or a group's shared link. The card shows the
name, the picture, the group's own description and who sent it, and NOTHING IS
ACCEPTED OR ASKED WITHOUT A PRESS.

FOUND FROM ANY BROWSER. A link's token stays in the browser that opened it,
and a phone often finishes a sign-in in another. So an emailed invitation is
found by the account's own address, which signing in has proved is theirs; and
a group's link by a row saying this person opened it, or signed in from it
(`group_link_openings`: the link's id, never its token).

  GET  /me/invitations                          what waits, newest first
  POST /me/invitations/open                     a link opened: what it is
  POST /me/invitations/{kind}/{id}/accept       an emailed one, accepted
  POST /me/invitations/group_link/{id}/ask      ask to join through a link
  DELETE /me/invitations/group_link/{id}        Not now
  GET  /me/invitations/{kind}/{id}/cover/url    its picture

FOUR KINDS: `group` and `gathering`, emailed; `group_link`, a link this person
opened and has not asked through; `join_request`, one they have, waiting for a
yes. A join through a link still waits for the admin's or a co-admin's yes
(api/group_links.py): this changes where the asking stands, never who decides.

WHO: the caller alone, about the caller alone. One sent to any other address,
or opened by anyone else, is a 404 byte-identical to a missing one. Accepting
and asking are the links' own (`redeem_group_invitation`,
`redeem_gathering_invitation`, `ask_to_join`), never copies.

WHAT SOMEONE NOT YET IN IS SHOWN: the name, the cover picture, a group's
description and the inviter's name, while the invitation, the link or their
request is live; the Privacy Policy says so. Never a member, a gathering, a
date, a photo or a word of the chat. A cover is never named by its photograph.

No address and no token is in an answer, and nothing is logged.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import covers, group_invitations, group_links, invitations
from app.api.deps import AuthContext, get_auth_context, get_db, normalize_email
from app.models import (
    Gathering,
    GatheringInvitation,
    GatheringInvitationPending,
    Group,
    GroupInvitationPending,
    GroupJoinRequest,
    GroupLink,
    GroupLinkOpening,
    InvitationChannel,
    MediaLayer,
    Membership,
    Person,
)
from app.services.group_links import VALID, link_status, remember_opening, resolve_link_token

router = APIRouter(prefix="/me/invitations", tags=["my-invitations"])

# The answers of `open`. The dead ones are the links' own words.
WAITING = "waiting"
ALREADY_IN = "already_accepted"
OTHER_ADDRESS = "other_address"


class InvitationKind(str, Enum):
    GROUP = "group"
    GATHERING = "gathering"


class OpenKind(str, Enum):
    GROUP = "group"
    GATHERING = "gathering"
    GROUP_LINK = "group_link"


class WaitingKind(str, Enum):
    GROUP = "group"
    GATHERING = "gathering"
    GROUP_LINK = "group_link"
    JOIN_REQUEST = "join_request"


class OpenBody(invitations.TokenBody):
    kind: OpenKind


def _not_found() -> HTTPException:
    return HTTPException(404, "No such invitation.")


def _own_address(ctx: AuthContext) -> Optional[str]:
    """The caller's address as a destination is stored, or None: an account
    with no address, or one the rule refuses, has no invitation waiting."""
    if ctx.person.email is None:
        return None
    try:
        return normalize_email(ctx.person.email)
    except ValueError:
        return None


def _live(model, address: str, now: datetime) -> tuple:
    """Live, and sent to this address: what the acceptance itself reads."""
    return (
        model.channel == InvitationChannel.EMAIL,
        model.destination == address,
        model.consumed_at.is_(None),
        model.revoked_at.is_(None),
        model.expires_at > now,
    )


def _in_group(person_id: UUID):
    """In the group already: a member, or its admin. Against `Group`."""
    return or_(
        Group.admin_person_id == person_id,
        exists().where(Membership.group_id == Group.id, Membership.person_id == person_id),
    )


def _in_gathering(ctx: AuthContext):
    """Invited already, or its host: someone who made or took over the
    gathering is in it. Against `Gathering`."""
    return or_(
        Gathering.host_account_id.is_not_distinct_from(ctx.person.account_id),
        exists().where(
            GatheringInvitation.gathering_id == Gathering.id,
            GatheringInvitation.person_id == ctx.person.id,
        ),
    )


def _emailed_to_groups(ctx: AuthContext, address: str, now: datetime):
    return (
        select(GroupInvitationPending, Group, Person.display_name, Person.anonymized_at)
        .join(Group, Group.id == GroupInvitationPending.group_id)
        .outerjoin(Person, Person.id == GroupInvitationPending.invited_by_person_id)
        .where(*_live(GroupInvitationPending, address, now), ~_in_group(ctx.person.id))
    )


def _emailed_to_gatherings(ctx: AuthContext, address: str, now: datetime):
    return (
        select(GatheringInvitationPending, Gathering, Person.display_name, Person.anonymized_at)
        .join(Gathering, Gathering.id == GatheringInvitationPending.gathering_id)
        .outerjoin(Person, Person.id == GatheringInvitationPending.invited_by_person_id)
        .where(*_live(GatheringInvitationPending, address, now), ~_in_gathering(ctx))
    )


def _requests(ctx: AuthContext):
    return (
        select(GroupJoinRequest, Group)
        .join(Group, Group.id == GroupJoinRequest.group_id)
        .where(
            GroupJoinRequest.person_id == ctx.person.id,
            GroupJoinRequest.decided_at.is_(None),
            ~_in_group(ctx.person.id),
        )
    )


def _openings(ctx: AuthContext, now: datetime):
    """The live links they opened, to a group they are neither in nor already
    waiting on."""
    return (
        select(GroupLinkOpening, Group)
        .join(GroupLink, GroupLink.id == GroupLinkOpening.link_id)
        .join(Group, Group.id == GroupLink.group_id)
        .where(
            GroupLinkOpening.person_id == ctx.person.id,
            GroupLink.revoked_at.is_(None),
            GroupLink.expires_at > now,
            ~_in_group(ctx.person.id),
            ~exists().where(
                GroupJoinRequest.group_id == Group.id,
                GroupJoinRequest.person_id == ctx.person.id,
                GroupJoinRequest.decided_at.is_(None),
            ),
        )
    )


def _cover(subject) -> Optional[dict]:
    """The cover's source and version, NEVER the photograph's id, a
    gathering's included: the reader is not in it yet."""
    if subject.cover_set_at is None:
        return None
    source = "photo" if subject.cover_media_id is not None else "upload"
    return {"source": source, "set_at": subject.cover_set_at.isoformat()}


def _item(kind: WaitingKind, row, subject, invited_by: Optional[str] = None) -> dict:
    group = kind is not WaitingKind.GATHERING
    return {
        "id": str(row.id),
        "kind": kind.value,
        "name": subject.name if group else subject.title,
        "description": subject.description if group else None,
        "cover": _cover(subject),
        "invited_by": invited_by,
    }


@router.get("")
async def my_invitations(
    ctx: AuthContext = Depends(get_auth_context), db: AsyncSession = Depends(get_db)
) -> dict:
    """**200** `{"invitations": [{"id", "kind", "name", "description",
    "cover", "invited_by"}]}`, newest first. `name` is the group's name or the
    gathering's title; `description` a group's own, or null; `cover`
    `{"source", "set_at"}` or null; `invited_by` the display name of whoever
    sent an emailed one, null once their account is gone and on a link. One to
    a place the caller is already in is left out. Writes nothing."""
    now = datetime.now(timezone.utc)
    address = _own_address(ctx)
    found = []
    if address is not None:
        for kind, query in (
            (WaitingKind.GROUP, _emailed_to_groups(ctx, address, now)),
            (WaitingKind.GATHERING, _emailed_to_gatherings(ctx, address, now)),
        ):
            for row, subject, inviter, gone in (await db.execute(query)).all():
                found.append((row.created_at, _item(kind, row, subject, inviter if gone is None else None)))
    for kind, query in ((WaitingKind.GROUP_LINK, _openings(ctx, now)), (WaitingKind.JOIN_REQUEST, _requests(ctx))):
        for row, subject in (await db.execute(query)).all():
            found.append((row.created_at, _item(kind, row, subject)))
    found.sort(key=lambda pair: pair[0], reverse=True)
    return {"invitations": [body for _, body in found]}


def _opened(status: str, *, id: Optional[UUID] = None, name: Optional[str] = None) -> dict:
    return {"status": status, "id": str(id) if id is not None else None, "name": name}


@router.post("/open")
async def open_invitation(
    body: OpenBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A LINK OPENED, SIGNED IN: what it is, and never an acceptance. **200**
    `{"status", "id", "name"}`:

    `waiting`          it is theirs, and its card is on Groups now (a group's
                       link is remembered for them here, which asks nothing);
    `already_accepted` they are in already, `id` the group's or gathering's;
    `other_address`    an emailed one sent to another address, `name` what it
                       is to and never that address; nothing is written, and
                       the landing asks (CK-101);
    `expired` | `used` | `revoked` | `invalid`   the links' own.

    One sent to the caller for a place they are already in is spent, as
    opening it always has: nobody is left waiting on them."""
    now = datetime.now(timezone.utc)
    if body.kind is OpenKind.GROUP_LINK:
        status, link = await resolve_link_token(db, body.token, now)
        if status != VALID or link is None:
            return _opened(status)
        if await db.scalar(select(Group.id).where(Group.id == link.group_id, _in_group(ctx.person.id))):
            return _opened(ALREADY_IN, id=link.group_id)
        await remember_opening(db, link, ctx.person.id)
        await db.commit()
        return _opened(WAITING)

    group = body.kind is OpenKind.GROUP
    resolve = group_invitations._resolve_token if group else invitations._resolve_token
    status, row = await resolve(db, body.token, now)
    if row is None or status not in (VALID, "used"):
        return _opened(status)
    subject_id = row.group_id if group else row.gathering_id
    if group:
        query = select(Group.name, _in_group(ctx.person.id)).where(Group.id == subject_id)
    else:
        query = select(Gathering.title, _in_gathering(ctx)).where(Gathering.id == subject_id)
    found = (await db.execute(query)).one_or_none()
    if found is None:
        return _opened("invalid")
    name, already_in = found
    if already_in:
        if status == VALID and invitations.sent_to_caller(row, ctx.person.email):
            await _accept(db, ctx, group, row, now)
        return _opened(ALREADY_IN, id=subject_id)
    if status != VALID:
        return _opened(status)
    if not invitations.sent_to_caller(row, ctx.person.email):
        return _opened(OTHER_ADDRESS, name=name)
    return _opened(WAITING)


async def _accept(db: AsyncSession, ctx: AuthContext, group: bool, row, now: datetime) -> dict:
    """The emailed link's own acceptance, on plain values captured before any
    write (CK-77.1). A spent, withdrawn or expired row is answered by the
    guarded consume inside, which finds nothing to spend."""
    if group:
        return await group_invitations.redeem_group_invitation(
            db,
            pending_id=row.id,
            group_id=row.group_id,
            person_id=ctx.person.id,
            account_id=ctx.person.account_id,
            now=now,
        )
    return await invitations.redeem_gathering_invitation(
        db,
        pending_id=row.id,
        gathering_id=row.gathering_id,
        person_id=ctx.person.id,
        invited_by_person_id=row.invited_by_person_id,
        now=now,
    )


@router.post("/{kind}/{invitation_id}/accept")
async def accept_my_invitation(
    kind: InvitationKind,
    invitation_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Accept one sent to the caller's own address. The emailed link's own
    answers: **200** `{"status", "group_id"}` or `{"status", "gathering_id"}`,
    the status `accepted`, `already_accepted`, `expired`, `used` or `revoked`,
    the id null on the last three. **404** for one that is missing or was sent
    to anyone else, the same body for both."""
    address = _own_address(ctx)
    now = datetime.now(timezone.utc)
    group = kind is InvitationKind.GROUP
    model = GroupInvitationPending if group else GatheringInvitationPending
    row = (
        None
        if address is None
        else await db.scalar(
            select(model).where(
                model.id == invitation_id,
                model.channel == InvitationChannel.EMAIL,
                model.destination == address,
            )
        )
    )
    if row is None:
        raise _not_found()
    return await _accept(db, ctx, group, row, now)


@router.post("/group_link/{opening_id}/ask")
async def ask_through_opened_link(
    opening_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """ASK TO JOIN, through a link this person opened. The link's own answers
    (`POST /group-links/join`): **200** `{"status", "group_id"}`, `requested`,
    `pending`, `already_member` with the id, or `expired` or `revoked`.
    **404** for an opening that is missing or someone else's. **429** past the
    group's rate limit."""
    now = datetime.now(timezone.utc)
    found = (
        await db.execute(
            select(GroupLink, Group)
            .join(GroupLinkOpening, GroupLinkOpening.link_id == GroupLink.id)
            .join(Group, Group.id == GroupLink.group_id)
            .where(GroupLinkOpening.id == opening_id, GroupLinkOpening.person_id == ctx.person.id)
        )
    ).one_or_none()
    if found is None:
        raise _not_found()
    link, group = found
    status = link_status(link, now)
    if status != VALID:
        return {"status": status, "group_id": None}
    return await group_links.ask_to_join(db, ctx, group, now)


@router.delete("/group_link/{opening_id}", status_code=204)
async def not_now(
    opening_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """NOT NOW: the card goes, and nobody is told. Opening the link again
    brings it back. **204**, for one already gone too."""
    await db.execute(
        delete(GroupLinkOpening).where(
            GroupLinkOpening.id == opening_id, GroupLinkOpening.person_id == ctx.person.id
        )
    )
    await db.commit()


@router.get("/{kind}/{invitation_id}/cover/url")
async def my_invitation_cover_url(
    kind: WaitingKind,
    invitation_id: UUID,
    layer: MediaLayer,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One layer of the picture of what waits, for the caller, for exactly as
    long as the list above shows it: the same four questions, asked by id. The
    subject's own cover answer (api/covers.py): 422 for `archival`, 409
    `no_cover`. **404** for anything the list would not show them."""
    now = datetime.now(timezone.utc)
    address = _own_address(ctx)
    emailed = kind in (WaitingKind.GROUP, WaitingKind.GATHERING)
    if emailed and address is None:
        raise _not_found()
    if kind is WaitingKind.GROUP:
        query = _emailed_to_groups(ctx, address, now).where(GroupInvitationPending.id == invitation_id)
    elif kind is WaitingKind.GATHERING:
        query = _emailed_to_gatherings(ctx, address, now).where(GatheringInvitationPending.id == invitation_id)
    elif kind is WaitingKind.GROUP_LINK:
        query = _openings(ctx, now).where(GroupLinkOpening.id == invitation_id)
    else:
        query = _requests(ctx).where(GroupJoinRequest.id == invitation_id)
    found = (await db.execute(query)).one_or_none()
    if found is None:
        raise _not_found()
    subject = found[1]
    if kind is WaitingKind.GATHERING:
        return await covers.serve_gathering_cover(db, subject.id, layer)
    return await covers.serve_group_cover(db, subject.id, layer)

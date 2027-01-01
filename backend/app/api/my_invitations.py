"""The invitations waiting for the signed-in person (CK-119.1).

An emailed invitation's link carries its token, and the app keeps that token
in the browser that opened it while the person signs in. When the sign-in
email's link opens in another browser, as a phone's mail app often does, the
token is not there: the person has an account, lands on Groups with nothing
in it, and the invitation still waits. So Groups asks here, by the one thing
that is the same in every browser, the account's own address.

`GET /me/invitations` lists the LIVE emailed invitations, to a group or to a
gathering, sent to the caller's own address, which signing in has proved is
theirs. `POST /me/invitations/{kind}/{invitation_id}/accept` accepts one, and
only on a press: reading the list writes nothing and joins nothing.

WHO: the caller alone, about the caller alone. An invitation sent to any other
address is a 404 byte-identical to a missing one, whoever asks. The acceptance
is the emailed link's own (`redeem_group_invitation`,
`redeem_gathering_invitation`), never a copy: the same guarded consume, the
same join line and places, the same row lock on a group's gathering.

What it tells the invited person is what the invitation email told them: who
invited them, and to what. No address and no token is in an answer, and
nothing is logged.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import group_invitations, invitations
from app.api.deps import AuthContext, get_auth_context, get_db, normalize_email
from app.models import (
    Gathering,
    GatheringInvitation,
    GatheringInvitationPending,
    Group,
    GroupInvitationPending,
    InvitationChannel,
    Membership,
    Person,
)

router = APIRouter(prefix="/me/invitations", tags=["my-invitations"])


class InvitationKind(str, Enum):
    GROUP = "group"
    GATHERING = "gathering"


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


@router.get("")
async def my_invitations(
    ctx: AuthContext = Depends(get_auth_context), db: AsyncSession = Depends(get_db)
) -> dict:
    """**200** `{"invitations": [{"id", "kind", "name", "invited_by"}]}`,
    newest first: `kind` is `group` or `gathering`, `name` the group's name or
    the gathering's title, `invited_by` the inviter's display name, null once
    their account is gone. One to a place the caller is already in is left
    out. Writes nothing."""
    address = _own_address(ctx)
    if address is None:
        return {"invitations": []}
    now = datetime.now(timezone.utc)
    to_groups = (
        select(GroupInvitationPending, Group.name, Person.display_name, Person.anonymized_at)
        .join(Group, Group.id == GroupInvitationPending.group_id)
        .outerjoin(Person, Person.id == GroupInvitationPending.invited_by_person_id)
        .where(
            *_live(GroupInvitationPending, address, now),
            ~exists().where(
                Membership.group_id == GroupInvitationPending.group_id,
                Membership.person_id == ctx.person.id,
            ),
        )
    )
    to_gatherings = (
        select(GatheringInvitationPending, Gathering.title, Person.display_name, Person.anonymized_at)
        .join(Gathering, Gathering.id == GatheringInvitationPending.gathering_id)
        .outerjoin(Person, Person.id == GatheringInvitationPending.invited_by_person_id)
        .where(
            *_live(GatheringInvitationPending, address, now),
            ~exists().where(
                GatheringInvitation.gathering_id == GatheringInvitationPending.gathering_id,
                GatheringInvitation.person_id == ctx.person.id,
            ),
            # Someone who made or took over the gathering is in it already.
            Gathering.host_account_id.is_distinct_from(ctx.person.account_id),
        )
    )
    found = []
    for kind, query in ((InvitationKind.GROUP, to_groups), (InvitationKind.GATHERING, to_gatherings)):
        for row, name, inviter, gone in (await db.execute(query)).all():
            found.append(
                (
                    row.created_at,
                    {
                        "id": str(row.id),
                        "kind": kind.value,
                        "name": name,
                        "invited_by": inviter if gone is None else None,
                    },
                )
            )
    found.sort(key=lambda pair: pair[0], reverse=True)
    return {"invitations": [body for _, body in found]}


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
    # Plain values before any write (CK-77.1).
    person_id, account_id = ctx.person.id, ctx.person.account_id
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
        raise HTTPException(404, "No such invitation.")
    if group:
        # A spent, withdrawn or expired row is answered by the guarded consume
        # inside, which finds nothing to spend and reads the row's own status.
        return await group_invitations.redeem_group_invitation(
            db,
            pending_id=row.id,
            group_id=row.group_id,
            person_id=person_id,
            account_id=account_id,
            now=now,
        )
    return await invitations.redeem_gathering_invitation(
        db,
        pending_id=row.id,
        gathering_id=row.gathering_id,
        person_id=person_id,
        invited_by_person_id=row.invited_by_person_id,
        now=now,
    )

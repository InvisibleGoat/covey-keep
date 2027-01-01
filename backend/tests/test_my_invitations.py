"""CK-119.1 — the invitations waiting for the signed-in person.

An invitation's token lives in the browser that opened its link, so a sign-in
that finishes in another browser lands on Groups with nothing in it while the
invitation still waits. `GET /me/invitations` finds it by the account's own
address, and `POST /me/invitations/{kind}/{id}/accept` accepts it on a press.

Each rule runs on the three kinds of invitation: to a group, to a gathering on
its own, and to a group's gathering with its outside invitations on.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update

from app.models import GatheringInvitation, Membership, Person
from tests.test_gatherings import _signed_in_headers
from tests.test_invitation_other_address import INVITED, KINDS, OTHER, _snapshot, _world
from tests.test_outside_invitations import _off

each_kind = pytest.mark.parametrize("kind", KINDS)


async def _mine(client, headers) -> list[dict]:
    response = await client.get("/me/invitations", headers=headers)
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"invitations"}
    return response.json()["invitations"]


async def _accept(client, headers, item: dict):
    return await client.post(
        f"/me/invitations/{item['kind']}/{item['id']}/accept", headers=headers
    )


def _said(world) -> str:
    return "group" if world.kind == "group" else "gathering"


async def _stamp(db_session_factory, world, **values) -> None:
    async with db_session_factory() as db:
        await db.execute(
            update(world.pending_model)
            .where(world.pending_model.destination == INVITED)
            .values(**values)
        )
        await db.commit()


async def _rows(db_session_factory, world, address: str) -> int:
    """The places the person holds on the world's target."""
    async with db_session_factory() as db:
        person = await db.scalar(select(Person.id).where(Person.email == address))
        if world.kind == "group":
            query = select(Membership.id).where(
                Membership.group_id == world.target_id, Membership.person_id == person
            )
        else:
            query = select(GatheringInvitation.id).where(
                GatheringInvitation.gathering_id == world.target_id,
                GatheringInvitation.person_id == person,
            )
        return len((await db.scalars(query)).all())


@each_kind
async def test_a_person_who_lost_the_link_finds_it_and_gets_in(
    kind, client, capsys, db_session_factory
):
    """The report of 2026-12-29: signed up from the invitation, the token left
    in another browser, nothing in Groups, the invitation still waiting."""
    world = await _world(kind, client, capsys, db_session_factory)
    await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)

    before = await _snapshot(db_session_factory, world)
    [item] = await _mine(client, me)
    assert set(item) == {"id", "kind", "name", "description", "cover", "invited_by"}
    assert (item["kind"], item["name"]) == (_said(world), world.name)
    inviter = (await client.get("/auth/me", headers=world.inviter)).json()
    assert item["invited_by"] == inviter["display_name"]
    # Reading joins nothing and spends nothing.
    assert await _snapshot(db_session_factory, world) == before

    response = await _accept(client, me, item)
    assert response.status_code == 200
    assert response.json() == {"status": "accepted", world.id_key: world.target_id}
    assert await _rows(db_session_factory, world, INVITED) == 1
    assert await _mine(client, me) == []
    path = "groups" if world.kind == "group" else "gatherings"
    assert (await client.get(f"/{path}/{world.target_id}", headers=me)).status_code == 200


@each_kind
async def test_nobody_else_sees_it_or_can_accept_it(kind, client, capsys, db_session_factory):
    world = await _world(kind, client, capsys, db_session_factory)
    await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    [item] = await _mine(client, me)
    before = await _snapshot(db_session_factory, world)

    missing = await client.post(
        f"/me/invitations/{item['kind']}/{uuid4()}/accept", headers=world.inviter
    )
    assert missing.status_code == 404
    for headers in world.seats.values():
        assert await _mine(client, headers) == []
        refused = await _accept(client, headers, item)
        assert (refused.status_code, refused.content) == (404, missing.content)
    # The id under the other kind is nobody's invitation.
    wrong = {**item, "kind": "gathering" if item["kind"] == "group" else "group"}
    assert (await _accept(client, me, wrong)).status_code == 404
    assert (await _accept(client, me, {**item, "kind": "neither"})).status_code == 422
    for call in (client.get("/me/invitations"), _accept(client, {}, item)):
        assert (await call).status_code == 401
    assert await _snapshot(db_session_factory, world) == before


@each_kind
async def test_a_dead_one_is_not_listed_and_its_accept_writes_nothing(
    kind, client, capsys, db_session_factory
):
    world = await _world(kind, client, capsys, db_session_factory)
    await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    [item] = await _mine(client, me)
    now = datetime.now(timezone.utc)

    dead = (
        ("expired", {"expires_at": now - timedelta(seconds=1)}),
        ("revoked", {"expires_at": now, "revoked_at": now}),
        ("used", {"expires_at": now + timedelta(days=1), "revoked_at": None, "consumed_at": now}),
    )
    for status, values in dead:
        await _stamp(db_session_factory, world, **values)
        assert await _mine(client, me) == [], status
        response = await _accept(client, me, item)
        assert (response.status_code, response.json()) == (
            200,
            {"status": status, world.id_key: None},
        )
    assert await _rows(db_session_factory, world, INVITED) == 0


@each_kind
async def test_accepting_twice_or_twice_at_once_leaves_one_place(
    kind, client, capsys, db_session_factory
):
    world = await _world(kind, client, capsys, db_session_factory)
    await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    [item] = await _mine(client, me)

    both = await asyncio.gather(_accept(client, me, item), _accept(client, me, item))
    assert [r.status_code for r in both] == [200, 200]
    assert sorted(r.json()["status"] for r in both) == ["accepted", "already_accepted"]
    again = (await _accept(client, me, item)).json()
    assert again == {"status": "already_accepted", world.id_key: world.target_id}
    assert await _rows(db_session_factory, world, INVITED) == 1


@each_kind
async def test_someone_already_in_is_not_asked_again(kind, client, capsys, db_session_factory):
    world = await _world(kind, client, capsys, db_session_factory)
    await world.invite(world.already_in)
    assert await _mine(client, world.seats[world.already_in]) == []


@each_kind
async def test_the_address_is_matched_as_it_is_stored(kind, client, capsys, db_session_factory):
    """However the inviter typed it, and whatever case the account carries."""
    world = await _world(kind, client, capsys, db_session_factory)
    await world.invite("  Invited@Example.COM ")
    me = await _signed_in_headers(client, capsys, INVITED)
    assert len(await _mine(client, me)) == 1
    # An address that only looks like it is another person's.
    assert await _mine(client, world.seats[OTHER]) == []


@each_kind
async def test_a_deleted_inviter_is_not_named_and_nothing_is_logged(
    kind, client, capsys, db_session_factory, caplog
):
    world = await _world(kind, client, capsys, db_session_factory)
    token = await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    async with db_session_factory() as db:
        await db.execute(
            update(Person)
            .where(Person.id == text("(SELECT invited_by_person_id FROM "
                                     f"{world.pending_model.__tablename__} LIMIT 1)"))
            .values(anonymized_at=datetime.now(timezone.utc))
        )
        await db.commit()
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger="covey-keep"):
        [item] = await _mine(client, me)
        assert item["invited_by"] is None
        assert (await _accept(client, me, item)).json()["status"] == "accepted"
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("covey-keep")]
    assert not [line for line in ours if INVITED in line or token in line or item["name"] in line]


async def test_turning_outside_invitations_off_takes_it_away(client, capsys, db_session_factory):
    world = await _world("group_gathering", client, capsys, db_session_factory)
    await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    [item] = await _mine(client, me)
    await _off(client, world.inviter, world.target_id)
    assert await _mine(client, me) == []
    response = await _accept(client, me, item)
    assert response.json() == {"status": "revoked", "gathering_id": None}
    assert await _rows(db_session_factory, world, INVITED) == 0

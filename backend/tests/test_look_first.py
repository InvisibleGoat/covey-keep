"""CK-119.2 — look first, then join (Steven, 2027-01-01), and a group's
description.

Opening a link joins nothing and asks nothing: `POST /me/invitations/open`
says what it is, and `GET /me/invitations` holds its card. A group's shared
link is remembered for the person who opened it, or signed in from it, so the
card is there from any browser. The card's picture is served to whoever the
list shows it to, for as long as it does, and to nobody else.
"""

import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text, update

from app.models import GroupJoinRequest, GroupLink, GroupLinkOpening
from tests import test_covers as covers
from tests.test_account_deletion import delete_account
from tests.test_auth import LINK_RE, _verify
from tests.test_gatherings import _signed_in_headers
from tests.test_group_links import _make, _revoke, _token_of
from tests.test_group_membership import ADMIN, MEMBER, STRANGER, _cast, _person_id
from tests.test_invitation_other_address import (
    INVITED,
    KINDS,
    OTHER,
    _accept as _accept_by_link,
    _in,
    _snapshot,
    _world,
)
from tests.test_my_invitations import _accept, _mine, _said, _stamp
from tests.test_sign_up_by_group_link import NEWCOMER, _ask as _request_sign_in

each_kind = pytest.mark.parametrize("kind", KINDS)


async def _open(client, headers, kind: str, token: str):
    return await client.post("/me/invitations/open", json={"kind": kind, "token": token}, headers=headers)


async def _link(client, cast) -> str:
    made = await _make(client, cast.admin, cast.group_id)
    assert made.status_code == 201, made.text
    return _token_of(made.json())


async def _count(db_session_factory, model, *where) -> int:
    async with db_session_factory() as db:
        return await db.scalar(select(func.count()).select_from(model).where(*where))


async def _ask(client, headers, item: dict):
    return await client.post(f"/me/invitations/group_link/{item['id']}/ask", headers=headers)


async def _describe(client, headers, group_id: str, description):
    return await client.patch(f"/groups/{group_id}", json={"description": description}, headers=headers)


# --- a group's description ------------------------------------------------------------


async def test_a_group_is_described_by_the_people_who_run_it_and_read_by_its_members(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    path = f"/groups/{cast.group_id}"
    assert (await client.get(path, headers=cast.member)).json()["description"] is None
    # An ordinary member and a stranger can't, and draw the group's 404.
    for headers in (cast.member, cast.stranger):
        assert (await _describe(client, headers, cast.group_id, "Ours")).status_code == 404
    for headers, words in ((cast.admin, "  Three generations of Finches.\nAnd the dogs. "), (cast.co_admin, "Finches")):
        changed = await _describe(client, headers, cast.group_id, words)
        assert changed.status_code == 200, changed.text
        assert changed.json()["description"] == words.strip()
        assert (await client.get(path, headers=cast.member)).json()["description"] == words.strip()
    listed = (await client.get("/groups", headers=cast.member)).json()["groups"]
    assert [g["description"] for g in listed] == ["Finches"]
    # A rename leaves it alone; an explicit null removes it.
    renamed = await client.patch(path, json={"name": "The Finches"}, headers=cast.admin)
    assert (renamed.json()["name"], renamed.json()["description"]) == ("The Finches", "Finches")
    cleared = await _describe(client, cast.admin, cast.group_id, None)
    assert (cleared.json()["name"], cleared.json()["description"]) == ("The Finches", None)


async def test_a_description_is_refused_blank_or_past_500_and_may_come_with_a_new_group(client, capsys):
    me = await _signed_in_headers(client, capsys, ADMIN)
    for bad in ("", "   \n ", "x" * 501, "a\x00b"):
        response = await client.post("/groups", json={"name": "Lees", "description": bad}, headers=me)
        assert response.status_code == 422, bad
        assert [e["loc"] for e in response.json()["detail"]] == [["body", "description"]]
    made = await client.post("/groups", json={"name": "Lees", "description": "é" * 500}, headers=me)
    assert made.status_code == 201, made.text
    assert made.json()["description"] == "é" * 500
    group_id = made.json()["id"]
    for bad in ("", " ", "x" * 501):
        assert (await _describe(client, me, group_id, bad)).status_code == 422
    plain = await client.post("/groups", json={"name": "Lees", "description": None}, headers=me)
    assert plain.json()["description"] is None


# --- an emailed link, opened --------------------------------------------------------------


@each_kind
async def test_opening_an_invitation_of_ones_own_joins_nothing_and_its_card_waits(
    kind, client, capsys, db_session_factory
):
    world = await _world(kind, client, capsys, db_session_factory)
    token = await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    before = await _snapshot(db_session_factory, world)
    for _ in range(2):
        opened = await _open(client, me, _said(world), token)
        assert (opened.status_code, opened.json()) == (200, {"status": "waiting", "id": None, "name": None})
    assert await _snapshot(db_session_factory, world) == before
    assert not await _in(db_session_factory, world, INVITED)
    [item] = await _mine(client, me)
    assert (item["kind"], item["name"]) == (_said(world), world.name)
    assert (await _accept(client, me, item)).json()["status"] == "accepted"
    # Opened again once in: straight to the place.
    again = await _open(client, me, _said(world), token)
    assert again.json() == {"status": "already_accepted", "id": world.target_id, "name": None}


@each_kind
async def test_one_sent_to_another_address_asks_and_never_says_which(kind, client, capsys, db_session_factory):
    world = await _world(kind, client, capsys, db_session_factory)
    token = await world.invite(INVITED)
    before = await _snapshot(db_session_factory, world)
    opened = await _open(client, world.seats[OTHER], _said(world), token)
    assert opened.json() == {"status": "other_address", "id": None, "name": world.name}
    assert INVITED not in opened.text
    # Someone already in is taken there, and the invitation still waits for its own person.
    there = await _open(client, world.seats[world.already_in], _said(world), token)
    assert there.json() == {"status": "already_accepted", "id": world.target_id, "name": None}
    assert await _snapshot(db_session_factory, world) == before
    assert await _mine(client, world.seats[OTHER]) == []


@each_kind
async def test_a_dead_one_says_so_and_the_wrong_kind_is_no_invitation(kind, client, capsys, db_session_factory):
    world = await _world(kind, client, capsys, db_session_factory)
    token = await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    now = datetime.now(timezone.utc)
    wrong = "gathering" if _said(world) == "group" else "group"
    for kind_said, bad in ((_said(world), "not-a-token"), (wrong, token), ("group_link", token)):
        assert (await _open(client, me, kind_said, bad)).json() == {"status": "invalid", "id": None, "name": None}
    for status, values in (
        ("expired", {"expires_at": now - timedelta(seconds=1)}),
        ("revoked", {"expires_at": now, "revoked_at": now}),
        ("used", {"expires_at": now + timedelta(days=1), "revoked_at": None, "consumed_at": now}),
    ):
        await _stamp(db_session_factory, world, **values)
        assert (await _open(client, me, _said(world), token)).json() == {"status": status, "id": None, "name": None}
    assert (await _open(client, me, "neither", token)).status_code == 422
    assert (await _open(client, {}, _said(world), token)).status_code == 401


@each_kind
async def test_one_sent_to_someone_already_in_is_spent_on_opening(kind, client, capsys, db_session_factory):
    """Or the people who run the place would go on waiting for them."""
    world = await _world(kind, client, capsys, db_session_factory)
    token = await world.invite(world.already_in)
    opened = await _open(client, world.seats[world.already_in], _said(world), token)
    assert opened.json() == {"status": "already_accepted", "id": world.target_id, "name": None}
    assert await _count(
        db_session_factory,
        world.pending_model,
        world.pending_model.destination == world.already_in,
        world.pending_model.consumed_at.is_(None),
    ) == 0


async def test_a_page_from_before_still_accepts_on_its_own_route(client, capsys, db_session_factory):
    """A browser still on an older page sends the acceptance as it opens."""
    world = await _world("group", client, capsys, db_session_factory)
    token = await world.invite(INVITED)
    me = await _signed_in_headers(client, capsys, INVITED)
    assert (await _accept_by_link(client, world, me, token)).json()["status"] == "accepted"


# --- a group's shared link, opened ------------------------------------------------------------


async def test_opening_a_groups_link_asks_nothing_and_the_press_asks(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    await _describe(client, cast.admin, cast.group_id, "Three generations of Finches.")
    token = await _link(client, cast)
    for _ in range(2):
        opened = await _open(client, cast.stranger, "group_link", token)
        assert opened.json() == {"status": "waiting", "id": None, "name": None}
    assert await _count(db_session_factory, GroupJoinRequest) == 0
    [item] = await _mine(client, cast.stranger)
    assert item == {
        "id": item["id"],
        "kind": "group_link",
        "name": "Finch family",
        "description": "Three generations of Finches.",
        "cover": None,
        "invited_by": None,
    }
    assert token not in str(item) and token.split(".")[0] not in str(item)
    # Nobody else has it, or can use it.
    missing = await _ask(client, cast.stranger, {"id": str(uuid4())})
    assert missing.status_code == 404
    refused = await _ask(client, cast.member, item)
    assert (refused.status_code, refused.content) == (404, missing.content)
    assert await _mine(client, cast.member) == []
    # Nor someone else outside the group, whose own list stays empty.
    cousin = await _signed_in_headers(client, capsys, "cousin@example.com")
    assert await _mine(client, cousin) == []
    refused = await _ask(client, cousin, item)
    assert (refused.status_code, refused.content) == (404, missing.content)
    assert await _count(db_session_factory, GroupJoinRequest) == 0

    asked = await _ask(client, cast.stranger, item)
    assert (asked.status_code, asked.json()) == (200, {"status": "requested", "group_id": None})
    assert await _count(db_session_factory, GroupJoinRequest) == 1
    assert await _count(db_session_factory, GroupLinkOpening) == 0
    assert (await client.get(f"/groups/{cast.group_id}", headers=cast.stranger)).status_code == 404
    # It waits for a yes now, and says so; opening the link again changes nothing.
    [waiting] = await _mine(client, cast.stranger)
    assert (waiting["kind"], waiting["name"]) == ("join_request", "Finch family")
    assert await _mine(client, cousin) == []
    assert (await _open(client, cast.stranger, "group_link", token)).json()["status"] == "waiting"
    assert [i["kind"] for i in await _mine(client, cast.stranger)] == ["join_request"]
    assert await _count(db_session_factory, GroupLinkOpening) == 0
    # A yes lets them in, and the card goes.
    approved = await client.post(
        f"/groups/{cast.group_id}/join-requests/{waiting['id']}/approve", headers=cast.admin
    )
    assert approved.status_code == 200, approved.text
    assert await _mine(client, cast.stranger) == []
    there = await _open(client, cast.stranger, "group_link", token)
    assert there.json() == {"status": "already_accepted", "id": cast.group_id, "name": None}


async def test_not_now_puts_it_away_tells_nobody_and_opening_again_brings_it_back(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    token = await _link(client, cast)
    await _open(client, cast.stranger, "group_link", token)
    [item] = await _mine(client, cast.stranger)
    path = f"/me/invitations/group_link/{item['id']}"
    assert (await client.delete(path, headers=cast.member)).status_code == 204  # not theirs: nothing happens
    assert len(await _mine(client, cast.stranger)) == 1
    for _ in range(2):
        assert (await client.delete(path, headers=cast.stranger)).status_code == 204
        assert await _mine(client, cast.stranger) == []
    requests = await client.get(f"/groups/{cast.group_id}/join-requests", headers=cast.admin)
    assert requests.json() == {"join_requests": []}
    await _open(client, cast.stranger, "group_link", token)
    assert len(await _mine(client, cast.stranger)) == 1


async def test_a_links_card_lasts_as_long_as_the_link(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    token = await _link(client, cast)
    await _open(client, cast.stranger, "group_link", token)
    [item] = await _mine(client, cast.stranger)
    async with db_session_factory() as db:
        await db.execute(update(GroupLink).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        await db.commit()
    assert await _mine(client, cast.stranger) == []
    assert (await _ask(client, cast.stranger, item)).json() == {"status": "expired", "group_id": None}
    assert (await _open(client, cast.stranger, "group_link", token)).json()["status"] == "expired"
    # Another, turned off.
    token = await _link(client, cast)
    await _open(client, cast.stranger, "group_link", token)
    [item] = await _mine(client, cast.stranger)
    assert (await _revoke(client, cast.admin, cast.group_id)).status_code == 204
    assert await _mine(client, cast.stranger) == []
    assert (await _ask(client, cast.stranger, item)).json() == {"status": "revoked", "group_id": None}
    assert (await _open(client, cast.stranger, "group_link", token)).json()["status"] == "revoked"
    assert await _count(db_session_factory, GroupJoinRequest) == 0
    # The link's row reaped, what was opened goes with it.
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM group_links"))
        await db.commit()
    assert await _count(db_session_factory, GroupLinkOpening) == 0


async def test_a_member_opening_their_groups_link_is_taken_there(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    token = await _link(client, cast)
    for headers in (cast.admin, cast.co_admin, cast.member):
        opened = await _open(client, headers, "group_link", token)
        assert opened.json() == {"status": "already_accepted", "id": cast.group_id, "name": None}
    assert await _count(db_session_factory, GroupLinkOpening) == 0


async def test_an_emailed_invitation_accepted_settles_the_link_they_opened(client, capsys, db_session_factory):
    """And being removed later never brings its card back."""
    world = await _world("group", client, capsys, db_session_factory)
    made = await _make(client, world.inviter, world.target_id)
    me = await _signed_in_headers(client, capsys, INVITED)
    await _open(client, me, "group_link", _token_of(made.json()))
    await world.invite(INVITED)
    items = await _mine(client, me)
    assert sorted(i["kind"] for i in items) == ["group", "group_link"]
    await _accept(client, me, next(i for i in items if i["kind"] == "group"))
    person = await _person_id(db_session_factory, INVITED)
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM memberships WHERE person_id = :p"), {"p": person})
        await db.commit()
    assert await _mine(client, me) == []


# --- signing in from the link, in whichever browser ---------------------------------------------


@pytest.mark.parametrize("address", [NEWCOMER, STRANGER])
async def test_a_sign_in_that_began_at_the_link_finds_the_group_wherever_it_finishes(
    address, client, capsys, db_session_factory
):
    """A new address and one that has an account: the email's link opened in
    another browser, where nothing of the group's link is kept."""
    cast = await _cast(client, capsys, db_session_factory)
    token = await _link(client, cast)
    _, out = await _request_sign_in(client, capsys, address, token)
    assert await _count(db_session_factory, GroupLinkOpening) == 0  # asking for a sign-in proves nothing yet
    location = await _verify(client, LINK_RE.search(out).group(0))
    jwt = re.search(r"token=([^&]+)", location).group(1)
    me = {"Authorization": f"Bearer {jwt}"}
    [item] = await _mine(client, me)
    assert (item["kind"], item["name"]) == ("group_link", "Finch family")
    assert await _count(db_session_factory, GroupJoinRequest) == 0
    assert (await _ask(client, me, item)).json()["status"] == "requested"


async def test_a_sign_in_through_a_link_turned_off_meanwhile_or_by_a_member_keeps_nothing(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    token = await _link(client, cast)
    _, out = await _request_sign_in(client, capsys, MEMBER, token)
    await _verify(client, LINK_RE.search(out).group(0))
    _, out = await _request_sign_in(client, capsys, STRANGER, token)
    await _revoke(client, cast.admin, cast.group_id)
    assert "token=" in await _verify(client, LINK_RE.search(out).group(0))
    assert await _count(db_session_factory, GroupLinkOpening) == 0


async def test_deleting_an_account_forgets_the_links_it_opened(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    await _open(client, cast.stranger, "group_link", await _link(client, cast))
    assert await _count(db_session_factory, GroupLinkOpening) == 1
    assert (await delete_account(client, cast.stranger)).status_code == 204
    assert await _count(db_session_factory, GroupLinkOpening) == 0


# --- the picture -----------------------------------------------------------------------------------


async def _picture(client, headers, item: dict, layer: str = "web"):
    return await client.get(f"/me/invitations/{item['kind']}/{item['id']}/cover/url?layer={layer}", headers=headers)


async def test_the_card_has_the_picture_and_only_while_it_waits(client, capsys, db_session_factory):
    """A group's own picture, chosen from a gathering the invited person
    can't see: it is never named, and it goes with the card."""
    w = await covers._world(client, capsys, db_session_factory)
    made = await _make(client, w.admin, w.group_id)
    await _open(client, w.stranger, "group_link", _token_of(made.json()))
    [item] = await _mine(client, w.stranger)
    assert item["cover"] is None
    none_yet = await _picture(client, w.stranger, item)
    assert (none_yet.status_code, none_yet.json()["detail"]["code"]) == (409, "no_cover")

    assert (await covers._set(client, w.admin, "groups", w.group_id, w.photo)).status_code == 200
    members = (await client.get(f"/groups/{w.group_id}", headers=w.member)).json()["cover"]
    [item] = await _mine(client, w.stranger)
    assert item["cover"] == members == {"source": "photo", "set_at": members["set_at"]}
    for layer in ("web", "thumbnail"):
        served = await _picture(client, w.stranger, item, layer)
        assert served.status_code == 200, served.text
        own = (await client.get(f"/groups/{w.group_id}/cover/url?layer={layer}", headers=w.member)).json()
        assert set(served.json()) == set(own)
        assert served.json()["url"].split("?")[0] == own["url"].split("?")[0]
    assert (await _picture(client, w.stranger, item, "archival")).status_code == 422
    # Nobody else, by its id or by the group's own route.
    missing = await _picture(client, w.stranger, {**item, "id": str(uuid4())})
    assert missing.status_code == 404
    for headers in (w.member, w.left):
        refused = await _picture(client, headers, item)
        assert (refused.status_code, refused.content) == (404, missing.content)
    assert (await client.get(f"/groups/{w.group_id}/cover/url?layer=web", headers=w.stranger)).status_code == 404
    for kind in ("group", "gathering", "join_request"):
        assert (await _picture(client, w.stranger, {**item, "kind": kind})).status_code == 404

    # Asked: the same picture on the request, and none by the link's card.
    await _ask(client, w.stranger, item)
    [waiting] = await _mine(client, w.stranger)
    assert (await _picture(client, w.stranger, waiting)).status_code == 200
    assert (await _picture(client, w.stranger, item)).status_code == 404
    await client.post(f"/groups/{w.group_id}/join-requests/{waiting['id']}/decline", headers=w.admin)
    assert await _mine(client, w.stranger) == []
    assert (await _picture(client, w.stranger, waiting)).status_code == 404


async def test_an_emailed_invitations_picture_is_its_own_persons_alone(client, capsys, db_session_factory):
    w = await covers._world(client, capsys, db_session_factory)
    for kind, subject in (("groups", w.group_id), ("gatherings", w.gathering_id)):
        assert (await covers._set(client, w.admin, kind, subject, w.photo)).status_code == 200
    on = await client.put(f"/gatherings/{w.gathering_id}/outside-invitations", json={"on": True}, headers=w.admin)
    assert on.status_code == 200, on.text
    for path in (f"/groups/{w.group_id}/invitations", f"/gatherings/{w.gathering_id}/invitations"):
        sent = await client.post(path, json={"channel": "EMAIL", "destination": INVITED}, headers=w.admin)
        assert sent.status_code == 201, sent.text
    me = await _signed_in_headers(client, capsys, INVITED)
    items = await _mine(client, me)
    assert sorted(i["kind"] for i in items) == ["gathering", "group"]
    for item in items:
        # A gathering's own members are told which photograph; they are not.
        assert set(item["cover"]) == {"source", "set_at"} and w.photo not in str(item)
        assert (await _picture(client, me, item)).status_code == 200
        assert (await _picture(client, w.stranger, item)).status_code == 404
        assert (await _picture(client, {}, item)).status_code == 401
    async with db_session_factory() as db:
        for table in ("group_invitations_pending", "gathering_invitations_pending"):
            await db.execute(text(f"UPDATE {table} SET revoked_at = now(), expires_at = now()"))
        await db.commit()
    for item in items:
        assert (await _picture(client, me, item)).status_code == 404


async def test_what_waits_says_nothing_else_and_nothing_is_logged(client, capsys, db_session_factory, caplog):
    w = await covers._world(client, capsys, db_session_factory)
    await _describe(client, w.admin, w.group_id, "Secret words about us")
    token = _token_of((await _make(client, w.admin, w.group_id)).json())
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger="covey-keep"):
        await _open(client, w.stranger, "group_link", token)
        [item] = await _mine(client, w.stranger)
        await _ask(client, w.stranger, item)
    assert set(item) == {"id", "kind", "name", "description", "cover", "invited_by"}
    for hidden in (w.group_id, w.gathering_id, w.photo, str(w.admin_person), ADMIN, token):
        assert hidden not in str(item)
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("covey-keep")]
    assert not [line for line in ours if "Secret words" in line or token in line or "Finch" in line]


# --- 0048, and the verifier -----------------------------------------------------------------------


NEW_LINES = (
    "groups.description is nullable",
    "CHECK ck_groups_description_length exists",
    "group_link_openings holds id, link_id, person_id and created_at, and nothing else",
    "group_link_openings goes with its link, and nothing cascades from its person",
    "a person opened a link once: group_link_openings (link_id, person_id) is unique",
    "index ix_group_link_openings_person_id is on group_link_openings (person_id)",
    "no opened link is kept for a deleted account",
)


async def test_the_table_itself_refuses_a_blank_or_long_description(client, capsys, db_session_factory):
    cast = await _cast(client, capsys, db_session_factory)
    for bad in ("", "  ", "x" * 501):
        async with db_session_factory() as db:
            with pytest.raises(Exception, match="ck_groups_description_length"):
                await db.execute(
                    text("UPDATE groups SET description = :d WHERE id = :g"), {"d": bad, "g": UUID(cast.group_id)}
                )


async def test_the_verifier_reads_0048_and_sees_a_deleted_accounts_opening(client, capsys, db_session_factory):
    from tests.test_billing import _verifier

    cast = await _cast(client, capsys, db_session_factory)
    await _open(client, cast.stranger, "group_link", await _link(client, cast))
    passed, failed, code, out = _verifier()
    assert (passed, failed, code) == (599, 0, 0), out
    for line in NEW_LINES:
        assert out.count(line) == 1, line
    person = await _person_id(db_session_factory, STRANGER)
    async with db_session_factory() as db:
        await db.execute(
            text("UPDATE people SET anonymized_at = now(), email = NULL WHERE id = :p"), {"p": person}
        )
        await db.commit()
    *_, out = _verifier()
    [bad] = [line for line in out.splitlines() if "no opened link is kept" in line]
    assert "FAIL" in bad and "1 kept" in bad

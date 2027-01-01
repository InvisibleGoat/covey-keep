"""CK-112 — version 7 published, and asking again when it changes. CK-114 —
version 8, CK-115 — version 9, CK-116 — version 10, CK-119 — version 11, and CK-119.2 — version 12,
and every pin moved one each time: 12 the current version, 11 the old bundle's and every
account's after the push, 13 a number no text stands behind.

The values under test:

- THE GATE. Terms are current when the account's newest
  `tos_acceptances.version` equals `TOS_VERSION`. `get_auth_context` refuses
  a person whose terms are not current with 403 and the code
  `terms_not_accepted`, after the 401s and after the session slides; a
  second dependency, `get_auth_context_before_terms`, does everything else
  and serves exactly seven routes — `GET /auth/me`, `POST /auth/logout`,
  `POST /me/terms-acceptance`, `POST /me/account-deletion`, `GET /gatherings`,
  `GET /gatherings/{id}/media` and `POST /gatherings/{id}/media/downloads`.
  Every route in the app is enumerated: exactly those seven use the second,
  and every other route behind a session refuses, so a route added later is
  refused until someone names it.
- THE STATEMENTS. The newest version is read in the statement that already
  loads the person, so no request gains one.
- `/auth/me`'s `terms_current`, true exactly when the terms are current; a
  new account current with no extra step.
- ACCEPTING. `POST /me/terms-acceptance` with `{"version": 12}`: one row when
  the newest acceptance is older, nothing when current, 204 either way; any
  other version, or anything that is not a strict integer, a 422 at
  `version` with nothing written.
- OPENING A SIGN-IN LINK. Verify writes the acceptance for an existing account
  whose link carried a newer version than its newest — the box was ticked
  under the new label — and nothing for a link that carried an older or equal
  one.

An older acceptance is made two ways, as the deploy makes it: an account
signed up by asking for a link with version 11, as a browser on the old bundle
does; or an account made current through the route, whose acceptance is then
put back to 11 in the database, as every dev account stands after the push.
"""

import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.routing import APIRoute
from sqlalchemy import delete, event, select

from app.api import deps
from app.config import settings
from app.db import engine
from app.main import app
from app.models import Person, Session, TosAcceptance
from tests.test_auth import LINK_RE, TOKEN_REDIRECT_RE, _verify

# The seven routes the second dependency serves (THE DESIGN B.8), and no other.
SEVEN = {
    ("GET", "/auth/me"),
    ("POST", "/auth/logout"),
    ("POST", "/me/terms-acceptance"),
    ("POST", "/me/account-deletion"),
    ("GET", "/gatherings"),
    ("GET", "/gatherings/{gathering_id}/media"),
    ("POST", "/gatherings/{gathering_id}/media/downloads"),
}


async def _ask_for_link(client, capsys, address: str, version: int) -> str:
    response = await client.post(
        "/auth/request-link",
        json={"email": address, "tos_accepted": True, "tos_version": version},
    )
    assert response.status_code == 202, response.text
    match = LINK_RE.search(capsys.readouterr().out)
    assert match, "no magic link in console output"
    return match.group(0)


async def _sign_in_with(client, capsys, address: str, version: int) -> dict:
    """A sign-in from a bundle presenting `version`: a new account accepts it,
    an existing one keeps what it accepted unless the link carried newer."""
    location = await _verify(client, await _ask_for_link(client, capsys, address, version))
    assert TOKEN_REDIRECT_RE.match(location), location
    return {"Authorization": f"Bearer {location.split('#token=', 1)[1]}"}


async def _person(db_session_factory, address: str) -> Person:
    async with db_session_factory() as db:
        return (await db.execute(select(Person).where(Person.email == address))).scalar_one()


async def _versions(db_session_factory, address: str) -> list[int]:
    async with db_session_factory() as db:
        person = (await db.execute(select(Person).where(Person.email == address))).scalar_one()
        rows = (
            await db.execute(
                select(TosAcceptance.version)
                .where(TosAcceptance.person_id == person.id)
                .order_by(TosAcceptance.accepted_at, TosAcceptance.version)
            )
        ).scalars()
        return list(rows)


async def _put_back_to_9(db_session_factory, address: str) -> None:
    """Every dev account after the push: its newest acceptance is 11."""
    async with db_session_factory() as db:
        person = (await db.execute(select(Person).where(Person.email == address))).scalar_one()
        await db.execute(delete(TosAcceptance).where(TosAcceptance.person_id == person.id))
        db.add(TosAcceptance(person_id=person.id, version=11, accepted_at=datetime.now(timezone.utc)))
        await db.commit()


def _refused(response) -> bool:
    return response.status_code == 403 and response.json().get("detail", {}).get("code") == "terms_not_accepted"


# --- the gate ----------------------------------------------------------------------------


async def test_an_account_signed_up_with_version_11_is_refused_on_a_route_behind_a_session(client, capsys):
    headers = await _sign_in_with(client, capsys, "old-bundle@example.com", 11)
    response = await client.get("/groups", headers=headers)
    assert response.status_code == 403
    assert response.json() == {
        "detail": {"code": "terms_not_accepted", "message": "accept the current terms to continue"}
    }


async def test_an_older_acceptance_is_served_on_each_of_the_seven(client, capsys, db_session_factory):
    address = "pending@example.com"
    headers = await _sign_in_with(client, capsys, address, 12)
    made = await client.post(
        "/gatherings",
        json={"gathering_type": "potluck", "title": "Sunday Supper", "occurrences": [{"starts_at": "2026-09-01T18:00:00+00:00"}]},
        headers=headers,
    )
    assert made.status_code == 201, made.text
    gathering_id = made.json()["id"]
    await _put_back_to_9(db_session_factory, address)

    # A route behind a session refuses...
    assert _refused(await client.get(f"/gatherings/{gathering_id}", headers=headers))
    # ...and the seven serve.
    me = await client.get("/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["terms_current"] is False
    listed = await client.get("/gatherings", headers=headers)
    assert listed.status_code == 200 and [g["id"] for g in listed.json()["gatherings"]] == [gathering_id]
    media = await client.get(f"/gatherings/{gathering_id}/media", headers=headers)
    assert media.status_code == 200 and media.json()["media"] == []
    downloads = await client.post(
        f"/gatherings/{gathering_id}/media/downloads", json={"media_ids": [str(uuid.uuid4())]}, headers=headers
    )
    # The route's own refusal of an id it can't serve: the route ran.
    assert downloads.status_code in (404, 422) and not _refused(downloads), downloads.text
    asked = await client.post("/me/account-deletion", headers=headers)
    assert asked.status_code == 202, asked.text
    accepted = await client.post("/me/terms-acceptance", json={"version": 12}, headers=headers)
    assert accepted.status_code == 204, accepted.text
    await _put_back_to_9(db_session_factory, address)
    logout = await client.post("/auth/logout", headers=headers)
    assert logout.status_code == 204


async def test_a_refusal_comes_after_the_401s_and_after_the_session_slides(client, capsys, db_session_factory):
    address = "slides@example.com"
    headers = await _sign_in_with(client, capsys, address, 11)
    # No session: the 401, never the 403.
    assert (await client.get("/groups")).status_code == 401
    assert (await client.get("/groups", headers={"Authorization": "Bearer nonsense"})).status_code == 401
    # A session gone stale is still live: it slides, and then the refusal.
    person = await _person(db_session_factory, address)
    stale = datetime.now(timezone.utc) - timedelta(days=2)
    async with db_session_factory() as db:
        session = (await db.execute(select(Session).where(Session.person_id == person.id))).scalar_one()
        session.last_seen_at = stale
        await db.commit()
    assert _refused(await client.get("/groups", headers=headers))
    async with db_session_factory() as db:
        session = (await db.execute(select(Session).where(Session.person_id == person.id))).scalar_one()
        assert session.last_seen_at > stale + timedelta(days=1)


async def test_a_new_account_is_current_with_no_extra_step(client, capsys, db_session_factory):
    address = "new@example.com"
    headers = await _sign_in_with(client, capsys, address, 12)
    me = await client.get("/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["terms_current"] is True
    assert (await client.get("/groups", headers=headers)).status_code == 200
    assert await _versions(db_session_factory, address) == [12]


async def test_auth_me_says_terms_current_both_ways(client, capsys, db_session_factory):
    current = await _sign_in_with(client, capsys, "current@example.com", 12)
    older = await _sign_in_with(client, capsys, "older@example.com", 11)
    assert (await client.get("/auth/me", headers=current)).json()["terms_current"] is True
    assert (await client.get("/auth/me", headers=older)).json()["terms_current"] is False


async def test_no_request_gains_a_statement_the_newest_version_rides_the_persons_read(client, capsys):
    headers = await _sign_in_with(client, capsys, "counted@example.com", 12)
    # The first request slides the new session (an UPDATE); count the next.
    assert (await client.get("/auth/me", headers=headers)).status_code == 200
    made: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        made.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        assert (await client.get("/auth/me", headers=headers)).status_code == 200
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)
    # The session, then the person with their newest version: two, as before.
    assert len(made) == 2, made
    assert "FROM sessions" in made[0]
    assert "FROM people" in made[1] and "tos_acceptances" in made[1]


# --- every route, enumerated -------------------------------------------------------------


def _calls(dependant):
    for sub in dependant.dependencies:
        yield sub.call
        yield from _calls(sub)


def _api_routes(routes):
    # FastAPI 0.141 keeps an included router whole (`_IncludedRouter`); its
    # routes are its original router's (test_text_and_instants.py's walk).
    for route in routes:
        original = getattr(route, "original_router", None)
        if original is not None:
            yield from _api_routes(original.routes)
        elif isinstance(route, APIRoute):
            yield route


def _routes():
    for route in _api_routes(app.routes):
        calls = set(_calls(route.dependant))
        for method in route.methods:
            yield method, route.path, calls


def test_exactly_the_seven_use_the_second_dependency_and_no_route_uses_both():
    second = getattr(deps, "get_auth_context_before_terms", None)
    assert second is not None, "deps.get_auth_context_before_terms is missing"
    using_second = {(m, p) for m, p, calls in _routes() if second in calls}
    assert using_second == SEVEN
    both = {(m, p) for m, p, calls in _routes() if second in calls and deps.get_auth_context in calls}
    assert both == set()


async def test_every_other_route_behind_a_session_refuses_an_older_acceptance(client, capsys, monkeypatch):
    # The alerts routes too, which are no route at all while alerts are off.
    monkeypatch.setattr(settings, "alerts_mode", "on")
    headers = await _sign_in_with(client, capsys, "sweep@example.com", 11)
    gated = sorted((m, p) for m, p, calls in _routes() if deps.get_auth_context in calls)
    # Enough to be the app, not a handful: every router puts its routes here.
    assert len(gated) > 80, len(gated)
    assert not (set(gated) & SEVEN)
    not_refused = []
    for method, path in gated:
        concrete = re.sub(r"\{[^}]+\}", lambda _: str(uuid.uuid4()), path)
        response = await client.request(method, concrete, headers=headers, json={})
        if not _refused(response):
            not_refused.append((method, path, response.status_code))
    assert not_refused == []


# --- accepting ---------------------------------------------------------------------------


async def test_accepting_writes_one_row_then_nothing_and_answers_204_both_times(client, capsys, db_session_factory):
    address = "accepts@example.com"
    headers = await _sign_in_with(client, capsys, address, 11)
    assert _refused(await client.get("/groups", headers=headers))
    first = await client.post("/me/terms-acceptance", json={"version": 12}, headers=headers)
    assert first.status_code == 204 and first.content == b""
    assert await _versions(db_session_factory, address) == [11, 12]
    second = await client.post("/me/terms-acceptance", json={"version": 12}, headers=headers)
    assert second.status_code == 204
    assert await _versions(db_session_factory, address) == [11, 12]
    assert (await client.get("/groups", headers=headers)).status_code == 200
    assert (await client.get("/auth/me", headers=headers)).json()["terms_current"] is True
    async with db_session_factory() as db:
        row = (
            await db.execute(select(TosAcceptance).where(TosAcceptance.version == 12))
        ).scalar_one()
        # The version, the time and the network address, as sign-up writes.
        assert row.accepted_at is not None
        assert row.accepted_ip is not None


async def test_a_current_account_accepting_writes_nothing(client, capsys, db_session_factory):
    address = "already@example.com"
    headers = await _sign_in_with(client, capsys, address, 12)
    response = await client.post("/me/terms-acceptance", json={"version": 12}, headers=headers)
    assert response.status_code == 204
    assert await _versions(db_session_factory, address) == [12]


async def test_any_version_but_9_is_a_422_at_version_with_nothing_written(client, capsys, db_session_factory):
    address = "strict@example.com"
    headers = await _sign_in_with(client, capsys, address, 11)
    for body in ({"version": 11}, {"version": 13}, {"version": 1}, {"version": "12"}, {"version": 12.0}, {"version": True}, {}):
        response = await client.post("/me/terms-acceptance", json=body, headers=headers)
        assert response.status_code == 422, (body, response.text)
        assert [tuple(err["loc"]) for err in response.json()["detail"]] == [("body", "version")], body
    extra = await client.post("/me/terms-acceptance", json={"version": 12, "other": 1}, headers=headers)
    assert extra.status_code == 422
    assert await _versions(db_session_factory, address) == [11]


# --- opening a sign-in link --------------------------------------------------------------


async def test_verify_writes_the_acceptance_for_an_existing_account_whose_link_carried_10(client, capsys, db_session_factory):
    address = "returning@example.com"
    await _sign_in_with(client, capsys, address, 11)
    assert await _versions(db_session_factory, address) == [11]
    headers = await _sign_in_with(client, capsys, address, 12)
    assert await _versions(db_session_factory, address) == [11, 12]
    assert (await client.get("/auth/me", headers=headers)).json()["terms_current"] is True
    assert (await client.get("/groups", headers=headers)).status_code == 200


async def test_verify_writes_nothing_for_an_existing_account_whose_link_carried_9(client, capsys, db_session_factory):
    address = "stale-again@example.com"
    await _sign_in_with(client, capsys, address, 11)
    headers = await _sign_in_with(client, capsys, address, 11)
    assert await _versions(db_session_factory, address) == [11]
    assert (await client.get("/auth/me", headers=headers)).json()["terms_current"] is False
    # And a current account opening a link from the old bundle stays current,
    # with no second row.
    current = "current-old-link@example.com"
    await _sign_in_with(client, capsys, current, 12)
    headers = await _sign_in_with(client, capsys, current, 11)
    assert await _versions(db_session_factory, current) == [12]
    assert (await client.get("/auth/me", headers=headers)).json()["terms_current"] is True

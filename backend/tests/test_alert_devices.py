"""Alerts: the switch, a device's life, what a person chose, and a muted chat
(CK-119; app/api/alerts.py, app/services/alert_devices.py; migration 0047). Who
hears of what is tests/test_alerts.py's."""

import asyncio
import logging
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.services import alert_devices, alerts, push
from app.services.push import Answer, Outcome
from app.services.terms import TOS_VERSION
from tests.test_account_deletion import delete_account
from tests.test_alerts import (  # noqa: F401 — two fixtures
    THEIR_PUBLIC,
    THEIR_SECRET,
    Service,
    _choose,
    _everyone_on,
    _home,
    _mute,
    _told,
    _turn_on,
    on,
    service,
)
from tests.test_chat import _gsend, _sent
from tests.test_chat_schema import _assert_green, _assert_red, _planted_many
from tests.test_chat_timeline import OUTSIDER, _place
from tests.test_email_change import _capture_change_link, _verify
from tests.test_gatherings import _signed_in_headers
from tests.test_group_gatherings import _create_in_group
from tests.test_group_membership import VERIFIER_TOTAL, _group_404, _leave
from tests.test_groups import MISSING
from tests.test_outside_invitations import _gathering_404, _let_in, _off, _on
from tests.test_photo_count import _migrate, at_head_afterwards  # noqa: F401 — the fixture

ROUTES = (
    ("GET", "/me/alerts", None),
    ("PUT", "/me/alerts/device", {}),
    ("PATCH", "/me/alerts/device", {}),
    ("DELETE", "/me/alerts/device", None),
    ("PATCH", "/me/alerts", {}),
    ("PUT", f"/groups/{MISSING}/chat/mute", {"on": True}),
    ("PUT", f"/gatherings/{MISSING}/chat/mute", {"on": True}),
)
EVERY_KIND = {"messages": True, "photos": True, "invitations": True, "requests": True}


def _subscription(name: str = "phone", **other) -> dict:
    return {
        "address": f"https://fcm.googleapis.com/fcm/send/{name}",
        "p256dh": THEIR_PUBLIC,
        "auth": THEIR_SECRET,
        **other,
    }


async def _read(client, headers) -> dict:
    answer = await client.get("/me/alerts", headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _devices(db_session_factory) -> dict[str, tuple[str, bool]]:
    """Every device: its address's last part -> whose, and its own choice."""
    async with db_session_factory() as db:
        rows = await db.execute(
            text("SELECT d.address, p.email, d.shows_words FROM alert_devices d JOIN people p ON p.id = d.person_id")
        )
        return {address.rsplit("/", 1)[1]: (email, words) for address, email, words in rows}


# --- the switch ---------------------------------------------------------------------------------


async def test_where_alerts_are_off_nothing_of_them_is_there(client, capsys, db_session_factory):
    headers = await _signed_in_headers(client, capsys, "one@example.com")
    nowhere = await client.get("/no/such/path", headers=headers)
    for asked_by in (headers, {}):  # before anything else is asked
        for method, path, body in ROUTES:
            answer = await client.request(method, path, json=body, headers=asked_by)
            assert (answer.status_code, answer.content) == (404, nowhere.content), path
    assert (await client.get("/auth/me", headers=headers)).json()["alerts_offered"] is False
    assert await _devices(db_session_factory) == {}


async def test_where_they_are_on_a_person_reads_their_own_and_no_address(client, capsys, on, caplog):
    caplog.set_level(logging.DEBUG)
    headers = await _signed_in_headers(client, capsys, "one@example.com")
    for method, path, body in ROUTES:
        assert (await client.request(method, path, json=body)).status_code == 401, path
    assert (await client.get("/auth/me", headers=headers)).json()["alerts_offered"] is True
    first = await _read(client, headers)
    assert push.is_public(first["public_key"])
    assert first == {
        "public_key": first["public_key"],
        "device": {"on": False, "shows_words": False},
        **EVERY_KIND,
        "quiet_hours": None,
        "muted": {"groups": [], "gatherings": []},
    }
    caplog.clear()
    given = _subscription("a-device-nobody-else-may-know")
    answers = [
        await client.put("/me/alerts/device", json=given, headers=headers),
        await client.patch("/me/alerts/device", json={"shows_words": True}, headers=headers),
        await client.patch("/me/alerts/device", json={"subscription": given}, headers=headers),
        await client.get("/me/alerts", headers=headers),
        await client.get("/auth/me", headers=headers),
        # and refused, where a refusal could repeat it
        await client.put("/me/alerts/device", json={**given, "more": 1}, headers=headers),
        await client.put("/me/alerts/device", json={**given, "auth": "short"}, headers=headers),
        await client.put("/me/alerts/device", json={**given, "p256dh": None}, headers=headers),
    ]
    assert [a.status_code for a in answers] == [200, 200, 200, 200, 200, 422, 422, 422]
    assert answers[0].json() == {"on": True, "shows_words": False}
    assert answers[1].json() == answers[2].json() == answers[3].json()["device"] == {"on": True, "shows_words": True}
    said = caplog.text + "".join(a.text for a in answers)
    for secret in ("nobody-else-may-know", THEIR_PUBLIC, THEIR_SECRET):
        assert secret not in said


@pytest.mark.parametrize(
    "address",
    [
        "https://example.com/fcm/send/x",
        "http://fcm.googleapis.com/fcm/send/x",
        "https://fcm.googleapis.com.example.com/x",
        "https://fcm.googleapis.com@127.0.0.1/x",
        "https://127.0.0.1/x",
        "https://localhost:10000/x",
        "https://169.254.169.254/latest/meta-data",
        "https://covey-keep-db-prod/x",
        "https://fcm.googleapis.com:8443/x",
    ],
)
async def test_an_address_that_is_no_browser_makers_is_refused_and_never_repeated(
    client, capsys, db_session_factory, on, address
):
    headers = await _signed_in_headers(client, capsys, "one@example.com")
    refused = await client.put("/me/alerts/device", json=_subscription(address=address), headers=headers)
    assert refused.status_code == 422 and refused.json()["detail"][0]["loc"] == ["body", "address"]
    assert address not in refused.text
    await _turn_on(client, headers, "phone")
    refused = await client.patch(
        "/me/alerts/device", json={"subscription": _subscription(address=address)}, headers=headers
    )
    assert refused.status_code == 422 and address not in refused.text
    assert set(await _devices(db_session_factory)) == {"phone"}


# --- a device's life -------------------------------------------------------------------------------


async def test_on_is_one_device_a_sign_in_kept_as_it_was_when_asked_again(client, capsys, db_session_factory, on):
    phone = await _signed_in_headers(client, capsys, "one@example.com")
    laptop = await _signed_in_headers(client, capsys, "one@example.com")
    await _turn_on(client, phone, "phone", words=True)
    await _turn_on(client, laptop, "laptop")
    assert (await _read(client, laptop))["device"] == {"on": True, "shows_words": False}  # each its own
    await _turn_on(client, phone, "phone")
    await _turn_on(client, phone, "phone-renewed")
    assert await _devices(db_session_factory) == {
        "phone-renewed": ("one@example.com", True),
        "laptop": ("one@example.com", False),
    }


async def test_the_same_device_under_another_person_is_theirs_alone(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "shared", words=True)
    await _turn_on(client, family.stranger, "shared")
    assert await _devices(db_session_factory) == {"shared": ("stranger@example.com", False)}
    assert (await _read(client, family.invited))["device"]["on"] is False
    await _sent(await _gsend(client, family.host, family.group, "For the family"))
    assert await _told(db_session_factory, service) == {}


async def test_an_address_moves_with_a_patch_too_and_two_at_once_leave_one(client, capsys, db_session_factory, on):
    one = await _signed_in_headers(client, capsys, "one@example.com")
    two = await _signed_in_headers(client, capsys, "two@example.com")
    await _turn_on(client, one, "one")
    await _turn_on(client, two, "two")
    moved = await client.patch("/me/alerts/device", json={"subscription": _subscription("one")}, headers=two)
    assert moved.status_code == 200, moved.text
    assert await _devices(db_session_factory) == {"one": ("two@example.com", False)}
    both = await asyncio.gather(
        *(client.put("/me/alerts/device", json=_subscription("same"), headers=h) for h in (one, two))
    )
    assert [r.status_code for r in both] == [200, 200]
    assert set(await _devices(db_session_factory)) == {"same"}


async def test_the_cap_ends_the_device_whose_app_was_away_longest(client, capsys, db_session_factory, on):
    signed_in = [await _signed_in_headers(client, capsys, "one@example.com") for _ in range(3)]
    async with db_session_factory() as db:
        person = await db.scalar(text("SELECT id FROM people WHERE email = 'one@example.com'"))
        for n in range(alert_devices.DEVICES_A_PERSON - 2):
            sign_in = await db.scalar(
                text(
                    "INSERT INTO sessions (person_id, expires_at) VALUES (:p, now() + interval '9 days') RETURNING id"
                ),
                {"p": person},
            )
            await alert_devices.turn_on(
                db, person, sign_in, f"https://fcm.googleapis.com/fcm/send/old-{n}", THEIR_PUBLIC, THEIR_SECRET
            )
        await db.execute(text("UPDATE alert_devices SET seen_at = now() - interval '1 day'"))
        await db.execute(text("UPDATE alert_devices SET seen_at = now() - interval '1 week' WHERE address LIKE '%old-3'"))
        await db.commit()
    for n, headers in enumerate(signed_in):
        await _turn_on(client, headers, f"new-{n}")
    kept = await _devices(db_session_factory)
    assert len(kept) == alert_devices.DEVICES_A_PERSON == 10
    assert "old-3" not in kept and {"new-0", "new-1", "new-2"} <= set(kept)


async def test_a_change_never_turns_one_on_and_off_is_off(client, capsys, db_session_factory, on):
    headers = await _signed_in_headers(client, capsys, "one@example.com")
    for body in ({"shows_words": True}, {"subscription": _subscription()}):
        refused = await client.patch("/me/alerts/device", json=body, headers=headers)
        assert refused.status_code == 409 and refused.json()["detail"]["code"] == "not_on"
    assert (await client.patch("/me/alerts/device", json={}, headers=headers)).status_code == 422
    await _turn_on(client, headers, "phone")
    for _ in range(2):
        assert (await client.delete("/me/alerts/device", headers=headers)).status_code == 204
    assert await _devices(db_session_factory) == {}


async def test_signing_out_ends_that_device_and_no_other(client, capsys, db_session_factory, on, service):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    laptop = await _signed_in_headers(client, capsys, "ingrid@example.com")
    await _turn_on(client, family.invited, "phone")
    await _turn_on(client, laptop, "laptop")
    await _sent(await _gsend(client, family.host, family.group, "One"))
    assert (await client.post("/auth/logout", headers=family.invited)).status_code == 204
    assert set(await _devices(db_session_factory)) == {"laptop"}
    assert set(await _told(db_session_factory, service)) == {"laptop"}


async def test_an_email_change_ends_the_devices_it_signs_out(client, capsys, db_session_factory, on):
    phone = await _signed_in_headers(client, capsys, "one@example.com")
    laptop = await _signed_in_headers(client, capsys, "one@example.com")
    await _turn_on(client, phone, "phone")
    await _turn_on(client, laptop, "laptop")
    await _verify(client, await _capture_change_link(client, capsys, laptop, "new@example.com"))
    assert await _devices(db_session_factory) == {"laptop": ("new@example.com", False)}


@pytest.mark.parametrize("over", ["expires_at = now() - interval '1 second'", "revoked_at = now()"])
async def test_a_sign_in_that_is_over_is_never_sent_to_and_its_device_is_cleared(
    client, capsys, db_session_factory, on, service, over
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "phone")
    await _turn_on(client, family.admin, "admin")
    async with db_session_factory() as db:
        await db.execute(
            text(
                f"UPDATE sessions SET {over} WHERE id = "
                "(SELECT session_id FROM alert_devices WHERE address LIKE '%/phone')"
            )
        )
        await db.commit()
    await _sent(await _gsend(client, family.host, family.group, "One"))
    assert set(await _told(db_session_factory, service)) == {"admin"}
    await alerts.clear(db_session_factory)
    assert set(await _devices(db_session_factory)) == {"admin"}


async def test_someone_the_terms_wait_for_is_sent_nothing_until_they_accept(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "invited")
    await _turn_on(client, family.admin, "admin")
    async with db_session_factory() as db:
        await db.execute(
            text(
                "UPDATE tos_acceptances SET version = version - 1 WHERE person_id = "
                "(SELECT person_id FROM alert_devices WHERE address LIKE '%/invited')"
            )
        )
        await db.commit()
    await _sent(await _gsend(client, family.host, family.group, "One"))
    assert set(await _told(db_session_factory, service)) == {"admin"}
    done = await client.post("/me/terms-acceptance", json={"version": TOS_VERSION}, headers=family.invited)
    assert done.status_code == 204, done.text
    async with db_session_factory() as db:
        await db.execute(text("DELETE FROM alert_holds"))
        await db.commit()
    await _sent(await _gsend(client, family.host, family.group, "Two"))
    assert set(await _told(db_session_factory, service)) == {"admin", "invited"}


async def test_deleting_an_account_leaves_nothing_of_its_alerts(client, capsys, db_session_factory, on):
    family = await _home(client, capsys, db_session_factory)
    await _everyone_on(client, family)
    await _choose(client, family.invited, photos=False)
    await _mute(client, family.invited, f"groups/{family.group}")
    await _mute(client, family.invited, f"gatherings/{family.open}")
    assert (await delete_account(client, family.invited)).status_code == 204
    async with db_session_factory() as db:
        for table in ("alert_settings", "chat_mutes"):
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
    assert "invited" not in await _devices(db_session_factory) and len(await _devices(db_session_factory)) == 6
    _assert_green()


async def test_a_device_whose_service_was_down_starts_afresh_with_a_new_address(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _turn_on(client, family.invited, "phone")
    service.answers = {"phone": Answer(Outcome.WAIT, 503, 3000)}
    await _sent(await _gsend(client, family.host, family.group, "One"))
    assert set(await _told(db_session_factory, service)) == {"phone"}
    await _turn_on(client, family.invited, "renewed")
    assert set(await _told(db_session_factory, service, timedelta(seconds=30))) == {"renewed"}


# --- what a person chose ----------------------------------------------------------------------------


async def test_choices_change_alone_and_follow_the_person(client, capsys, on):
    phone = await _signed_in_headers(client, capsys, "one@example.com")
    laptop = await _signed_in_headers(client, capsys, "one@example.com")
    said = await client.patch("/me/alerts", json={"photos": False}, headers=phone)
    assert said.json() == {**EVERY_KIND, "photos": False, "quiet_hours": None}
    said = await client.patch("/me/alerts", json={"quiet_hours": {"from": "22:00", "to": "07:30"}}, headers=laptop)
    assert said.json() == {**EVERY_KIND, "photos": False, "quiet_hours": {"from": "22:00", "to": "07:30"}}
    said = await client.patch("/me/alerts", json={"photos": True, "requests": False, "quiet_hours": None}, headers=phone)
    assert said.json() == {**EVERY_KIND, "requests": False, "quiet_hours": None}
    assert (await _read(client, laptop))["requests"] is False


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"photos": None},
        {"photos": "off"},
        {"everything": False},
        {"quiet_hours": {"from": "22:00"}},
        {"quiet_hours": {"from": "22:00", "to": "22:00"}},
        {"quiet_hours": {"from": "24:00", "to": "07:00"}},
        {"quiet_hours": {"from": "9:00", "to": "10:00"}},
        {"quiet_hours": {"from": "22:00:30", "to": "07:00"}},
        {"quiet_hours": {"from": 22, "to": 7}},
    ],
)
async def test_a_choice_that_is_none_is_refused(client, capsys, on, body):
    headers = await _signed_in_headers(client, capsys, "one@example.com")
    assert (await client.patch("/me/alerts", json=body, headers=headers)).status_code == 422
    assert (await _read(client, headers))["quiet_hours"] is None


# --- a muted chat --------------------------------------------------------------------------------------


async def test_a_chat_is_muted_by_who_can_read_it_and_nobody_else_can_tell(client, capsys, db_session_factory, on):
    family = await _home(client, capsys, db_session_factory)
    seats = ("host", "co_host", "invited", "admin", "sharer", "excluded")

    async def everything(headers) -> list:
        paths = (
            "/me/alerts",
            "/groups",
            f"/groups/{family.group}",
            f"/groups/{family.group}/members",
            f"/groups/{family.group}/chat",
            f"/gatherings/{family.open}",
            f"/gatherings/{family.open}/chat",
            f"/gatherings/{family.open}/places",
            "/chats/new",
        )
        said = []
        for path in paths:
            answer = await client.get(path, headers=headers)
            said.append((path, answer.status_code, {k: v for k, v in answer.json().items() if k != "as_of"}))
        return said

    before = {seat: await everything(getattr(family, seat)) for seat in seats if seat != "invited"}
    for _ in range(2):  # muted is muted
        await _mute(client, family.invited, f"groups/{family.group}")
        await _mute(client, family.invited, f"gatherings/{family.open}")
    assert (await _read(client, family.invited))["muted"] == {"groups": [family.group], "gatherings": [family.open]}
    assert {seat: await everything(getattr(family, seat)) for seat in seats if seat != "invited"} == before
    await _mute(client, family.invited, f"groups/{family.group}", False)
    assert (await _read(client, family.invited))["muted"] == {"groups": [], "gatherings": [family.open]}

    # Whoever can't read a chat is answered as if it weren't there.
    for headers in (family.sharer, family.excluded, family.stranger):
        for on_or_off in (True, False):
            done = await client.put(
                f"/gatherings/{family.open}/chat/mute", json={"on": on_or_off}, headers=headers
            )
            assert (done.status_code, done.content) == await _gathering_404(client, headers)
    done = await client.put(f"/groups/{family.group}/chat/mute", json={"on": True}, headers=family.stranger)
    assert (done.status_code, done.content) == await _group_404(client, family.stranger)
    assert (await client.put(f"/groups/{family.group}/chat/mute", json={"on": 1}, headers=family.host)).status_code == 422


async def test_a_mute_goes_with_the_way_in(client, capsys, db_session_factory, on):
    """Leaving the group, no longer invited, and an outsider let go: come back,
    and nothing is muted."""
    family = await _home(client, capsys, db_session_factory)
    await _on(client, family.host, family.open)
    outsider = await _let_in(client, capsys, family.host, family.open, OUTSIDER)
    await _mute(client, outsider, f"gatherings/{family.open}")
    await _mute(client, family.admin, f"gatherings/{family.open}")
    await _mute(client, family.sharer, f"groups/{family.group}")
    await _mute(client, family.admin, f"groups/{family.group}")
    await _place(client, family, family.open, "admin", "shared_with")
    assert (await _leave(client, family.sharer, family.group)).status_code == 204
    await _off(client, family.host, family.open)
    async with db_session_factory() as db:
        kept = list(await db.execute(text("SELECT p.email, c.gathering_id FROM chat_mutes c JOIN people p ON p.id = c.person_id")))
    assert [(email.split("@")[0], str(where)) for email, where in kept] == [("admin", family.container)]
    _assert_green()


async def test_nothing_a_left_out_person_can_ask_changes_with_the_gathering_kept_from_them(
    client, capsys, db_session_factory, on, service
):
    family = await _home(client, capsys, db_session_factory, gatherings=())
    await _everyone_on(client, family)
    before = await _read(client, family.excluded)
    made = await _create_in_group(
        client,
        family.host,
        family.group,
        title="Dad's 60th",
        invited=[family.places["co_host"], family.places["invited"]],
        left_out=[family.places["excluded"]],
    )
    family.secret = made["id"]
    await _mute(client, family.host, f"gatherings/{family.secret}")
    assert await _told(db_session_factory, service) == {
        seat: ("CoveyKeep", "You have something new") for seat in ("co_host", "invited")
    }
    assert await _read(client, family.excluded) == before
    done = await client.put(f"/gatherings/{family.secret}/chat/mute", json={"on": True}, headers=family.excluded)
    assert (done.status_code, done.content) == await _gathering_404(client, family.excluded)


# --- 0047, and the verifier -----------------------------------------------------------------------------


SHAPE = {
    "kinds": "alert_kind holds message, photo, invitation, request, admitted",
    "address": "alert_devices.address is unique",
    "sign_in": "alert_devices.session_id is unique",
    "devices": "alert_devices: each foreign key and its delete rule",
    "events": "alert_events: each foreign key and its delete rule",
    "both": "CHECK ck_alert_settings_quiet_hours_both_or_neither exists",
    "differ": "CHECK ck_alert_settings_quiet_hours_differ exists",
    "subject": "CHECK ck_alert_events_names_its_one_subject exists",
    "muted": "chat_mutes is keyed on (person_id, gathering_id)",
    "nobody": "what waits to be sent names no person and holds no word",
}
DATA = {
    "own": "every device's sign-in is its own person's",
    "day": "nothing waits to be sent for longer than a day",
    "readable": "nobody has muted a chat they can't read",
    "departed": "no device, choice or muted chat is a deleted account's",
}
NEW_LINES = 47


def test_the_verifier_counts_forty_seven_lines_more():
    assert VERIFIER_TOTAL == 545 + NEW_LINES + 7 == 599


async def test_the_verifiers_lines_pass_and_each_fails_on_its_plant(client, capsys, db_session_factory, on):
    family = await _home(client, capsys, db_session_factory)
    await _turn_on(client, family.host, "phone")
    await _choose(client, family.host, photos=False)
    await _mute(client, family.host, f"groups/{family.group}")
    await _sent(await _gsend(client, family.host, family.group, "One"))
    out = _assert_green()
    for label in (*SHAPE.values(), *DATA.values()):
        assert any(row.startswith(f"PASS  {label}") for row in out.splitlines()), label
    async with db_session_factory() as db:
        people = dict((await db.execute(text("SELECT split_part(email, '@', 1), id FROM people"))).all())
    params = {"h": people["member"], "s": people["stranger"], "c": UUID(family.container)}

    def dropped(table: str, name: str, again: str) -> tuple[str, str]:
        return f"ALTER TABLE {table} DROP CONSTRAINT {name}", f"ALTER TABLE {table} ADD CONSTRAINT {name} {again}"

    def renamed(table: str, name: str) -> tuple[str, str]:
        return (
            f"ALTER TABLE {table} RENAME CONSTRAINT {name} TO ck_planted",
            f"ALTER TABLE {table} RENAME CONSTRAINT ck_planted TO {name}",
        )

    plants = [
        (["address"], *dropped("alert_devices", "uq_alert_devices_address", "UNIQUE (address)")),
        (["sign_in"], *dropped("alert_devices", "uq_alert_devices_session_id", "UNIQUE (session_id)")),
        (
            ["devices"],
            *dropped(
                "alert_devices",
                "fk_alert_devices_session_id",
                "FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE",
            ),
        ),
        (
            ["events"],
            *dropped(
                "alert_events", "fk_alert_events_media_id", "FOREIGN KEY (media_id) REFERENCES media (id) ON DELETE CASCADE"
            ),
        ),
        (["muted"], *dropped("chat_mutes", "pk_chat_mutes", "PRIMARY KEY (person_id, gathering_id)")),
        (["both"], *renamed("alert_settings", "ck_alert_settings_quiet_hours_both_or_neither")),
        (["differ"], *renamed("alert_settings", "ck_alert_settings_quiet_hours_differ")),
        (["subject"], *renamed("alert_events", "ck_alert_events_names_its_one_subject")),
        (
            ["nobody"],
            "ALTER TABLE alert_events ADD COLUMN person_id uuid",
            "ALTER TABLE alert_events DROP COLUMN person_id",
        ),
        (["own"], "UPDATE alert_devices SET person_id = :s", "UPDATE alert_devices SET person_id = :h"),
        (
            ["day"],
            "UPDATE alert_events SET expires_at = expires_at + interval '1 minute'",
            "UPDATE alert_events SET expires_at = expires_at - interval '1 minute'",
        ),
        (
            ["readable"],
            "INSERT INTO chat_mutes (person_id, gathering_id) VALUES (:s, :c)",
            "DELETE FROM chat_mutes WHERE person_id = :s",
        ),
    ]
    every = {**SHAPE, **DATA}
    for keys, plant, undo in plants:
        async with _planted_many(db_session_factory, plant, undo, params):
            _assert_red([every[key] for key in keys])
    _assert_green()


async def test_the_verifier_finds_a_choice_a_deleted_account_left_behind(client, capsys, db_session_factory, on):
    headers = await _signed_in_headers(client, capsys, "one@example.com")
    async with db_session_factory() as db:
        person = await db.scalar(text("SELECT id FROM people WHERE email = 'one@example.com'"))
    assert (await delete_account(client, headers)).status_code == 204
    _assert_green()
    async with _planted_many(
        db_session_factory,
        "INSERT INTO alert_settings (person_id) VALUES (:p)",
        "DELETE FROM alert_settings WHERE person_id = :p",
        {"p": person},
    ):
        _assert_red([DATA["departed"]])


async def _tables(db_session_factory) -> tuple[str, set[str], int]:
    async with db_session_factory() as db:
        head = await db.scalar(text("SELECT version_num FROM alembic_version"))
        tables = set(
            await db.scalars(
                text("SELECT table_name FROM information_schema.tables WHERE table_name ~ '^(alert_|chat_mutes)'")
            )
        )
        return head, tables, await db.scalar(text("SELECT count(*) FROM pg_type WHERE typname = 'alert_kind'"))


async def test_0047_round_trip_leaves_the_chat_as_it_was_and_begins_empty(
    client, capsys, db_session_factory, on, at_head_afterwards
):
    family = await _home(client, capsys, db_session_factory)
    await _turn_on(client, family.host, "phone")
    await _mute(client, family.host, f"groups/{family.group}")
    said = await _sent(await _gsend(client, family.host, family.group, "Kept through"))
    six = {"alert_devices", "alert_settings", "chat_mutes", "alert_events", "alert_settled", "alert_holds"}
    assert await _tables(db_session_factory) == ("0048", six, 1)
    await _migrate("downgrade", "0046", capsys)
    assert await _tables(db_session_factory) == ("0046", set(), 0)
    await _migrate("upgrade", "head", capsys)
    assert await _tables(db_session_factory) == ("0048", six, 1)
    # Nothing backfilled: what was written before is told to no one.
    for table in sorted(six):
        async with db_session_factory() as db:
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 0, table
    read = await client.get(f"/groups/{family.group}/chat", headers=family.invited)
    assert [item["id"] for item in read.json()["items"]] == [said["id"]]
    _assert_green()


@pytest.mark.parametrize(
    "row",
    [
        "kind, post_id, media_id) VALUES ('message', :x, :x",
        "kind, media_id) VALUES ('message', :x",
        "kind) VALUES ('photo'",
        "kind, gathering_id) VALUES ('request', :x",
    ],
)
async def test_the_database_keeps_an_event_to_its_one_subject(db_session_factory, row):
    async with db_session_factory() as db:
        with pytest.raises(Exception, match="ck_alert_events_names_its_one_subject"):
            await db.execute(
                text(
                    "INSERT INTO alert_events (due_at, expires_at, "
                    + row.replace("VALUES (", "VALUES (now(), now(), ")
                    + ")"
                ),
                {"x": uuid4()} if ":x" in row else {},
            )


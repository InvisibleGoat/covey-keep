"""Text and instants the database can't hold, refused at their field (CK-107).

Until CK-107 a NUL in any text field outside the chat reached PostgreSQL and
was a 500; half an emoji (a lone surrogate, U+D800 to U+DFFF) was a 500
whose record printed up to forty characters of what was typed — a display
name, a gathering's title, the sign-in form's address; and an instant whose
offset has no UTC instant was a 500 printing it. Each is now a 422 at its
own field with the approved words, and nothing a person typed reaches a
record (`app/text.py`).

Path ids here are random: a body or a query is validated before a route
reads anything, so a refusal never needs a row to exist."""

import json
import logging
import typing
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from pydantic import AfterValidator, AwareDatetime, BaseModel, BeforeValidator

from app.main import app
from app.text import refuse_unholdable, refuse_unsavable, refuse_unsavable_throughout
from tests.test_gatherings import _signed_in_headers

CHARACTER = "Value error, This has a character that can't be saved. Try typing it again."
INSTANT = "Value error, That date can't be saved."

MARK = "zqmarkzq"
NUL = MARK + "\x00tail"
HALF_AN_EMOJI = MARK + "\ud83dtail"  # an emoji's first half, its second gone
LOW_HALF = MARK + "\udfffend"  # the surrogate range's last code point
FIRST_SURROGATE = MARK + "\ud800end"  # its first

GID, OID, MID, GRP = (str(uuid4()) for _ in range(4))
STARTS = "2026-09-01T18:00:00+00:00"


def _gathering(**over):
    body = {"gathering_type": "potluck", "title": "Picnic", "occurrences": [{"starts_at": STARTS}]}
    body.update(over)
    return body


# (label, method, url, body builder, loc, signed in) — every text field a
# route takes outside the chat, as STEP 1 enumerated them.
BODY_FIELDS = [
    ("sign-in address", "POST", "/auth/request-link",
     lambda x: {"email": x + "@example.com", "tos_accepted": True, "tos_version": 6}, ["body", "email"], False),
    ("display name", "PATCH", "/me/profile", lambda x: {"display_name": x}, ["body", "display_name"], True),
    ("time zone", "PATCH", "/me/profile", lambda x: {"timezone": x}, ["body", "timezone"], True),
    ("new address", "POST", "/me/email-change", lambda x: {"new_email": x + "@example.com"}, ["body", "new_email"], True),
    # CK-115: the sign-in code, refused at its field before it is any try.
    ("sign-in code", "POST", "/auth/verify-code",
     lambda x: {"request_id": "11111111-1111-4111-8111-111111111111", "code": x}, ["body", "code"], False),
    # CK-109: the typed confirmation went with `POST /me/delete`; the link's
    # token rides two bodies in its place.
    ("deletion link preview's token", "POST", "/auth/account-deletion/preview",
     lambda x: {"token": x}, ["body", "token"], False),
    ("deletion link confirm's token", "POST", "/auth/account-deletion/confirm",
     lambda x: {"token": x}, ["body", "token"], False),
    ("passkey's nickname", "POST", "/me/passkeys/register/complete",
     lambda x: {"credential": {}, "nickname": x}, ["body", "nickname"], True),
    ("passkey's transports", "POST", "/me/passkeys/register/complete",
     lambda x: {"credential": {"response": {"transports": [x]}}}, ["body", "credential"], True),
    ("passkey's sign-in id", "POST", "/auth/passkey/complete",
     lambda x: {"credential": {"rawId": x, "response": {}}}, ["body", "credential"], False),
    ("a key in a passkey's credential", "POST", "/auth/passkey/complete",
     lambda x: {"credential": {x: "a"}}, ["body", "credential"], False),
    ("gathering's title", "POST", "/gatherings", lambda x: _gathering(title=x), ["body", "title"], True),
    # On a potluck since CK-108, the memorial refused at its type: the text
    # type still refuses at this field before the field's own rule runs.
    ("decedent's name", "POST", "/gatherings",
     lambda x: _gathering(memorial_decedent_name=x), ["body", "memorial_decedent_name"], True),
    ("a new date's place", "POST", "/gatherings",
     lambda x: _gathering(occurrences=[{"starts_at": STARTS, "location": x}]), ["body", "occurrences", 0, "location"], True),
    ("a new date's map link", "POST", "/gatherings",
     lambda x: _gathering(occurrences=[{"starts_at": STARTS, "map_url": "https://maps.example.com/" + x}]),
     ["body", "occurrences", 0, "map_url"], True),
    ("renamed title", "PATCH", f"/gatherings/{GID}", lambda x: {"title": x}, ["body", "title"], True),
    ("renamed decedent", "PATCH", f"/gatherings/{GID}", lambda x: {"memorial_decedent_name": x},
     ["body", "memorial_decedent_name"], True),
    ("added date's place", "POST", f"/gatherings/{GID}/occurrences",
     lambda x: {"starts_at": STARTS, "location": x}, ["body", "location"], True),
    ("added date's map link", "POST", f"/gatherings/{GID}/occurrences",
     lambda x: {"starts_at": STARTS, "map_url": "https://maps.example.com/" + x}, ["body", "map_url"], True),
    ("edited place", "PATCH", f"/occurrences/{OID}", lambda x: {"location": x}, ["body", "location"], True),
    ("edited map link", "PATCH", f"/occurrences/{OID}",
     lambda x: {"map_url": "https://maps.example.com/" + x}, ["body", "map_url"], True),
    ("invitation's address", "POST", f"/gatherings/{GID}/invitations",
     lambda x: {"channel": "EMAIL", "destination": x + "@example.com"}, ["body", "destination"], True),
    ("invitation preview's token", "POST", "/invitations/preview", lambda x: {"token": x}, ["body", "token"], False),
    ("invitation acceptance's token", "POST", "/invitations/accept", lambda x: {"token": x}, ["body", "token"], True),
    ("companion's name", "PUT", f"/occurrences/{OID}/rsvp",
     lambda x: {"response": "yes", "companions": [x]}, ["body", "companions", 0], True),
    ("photo's filename", "POST", f"/gatherings/{GID}/media/intents",
     lambda x: {"items": [{"content_type": "image/jpeg", "size_bytes": 10, "filename": x}]},
     ["body", "items", 0, "filename"], True),
    ("photo's type", "POST", f"/gatherings/{GID}/media/intents",
     lambda x: {"items": [{"content_type": x, "size_bytes": 10}]}, ["body", "items", 0, "content_type"], True),
    ("caption", "PATCH", f"/media/{MID}", lambda x: {"caption": x}, ["body", "caption"], True),
    ("tag", "PATCH", f"/media/{MID}", lambda x: {"tags": [x]}, ["body", "tags", 0], True),
    ("group's name", "POST", "/groups", lambda x: {"name": x}, ["body", "name"], True),
    ("renamed group", "PATCH", f"/groups/{GRP}", lambda x: {"name": x}, ["body", "name"], True),
    ("group link preview's token", "POST", "/group-links/preview", lambda x: {"token": x}, ["body", "token"], False),
    ("group link join's token", "POST", "/group-links/join", lambda x: {"token": x}, ["body", "token"], True),
    ("group invitation's address", "POST", f"/groups/{GRP}/invitations",
     lambda x: {"channel": "EMAIL", "destination": x + "@example.com"}, ["body", "destination"], True),
    ("group invitation preview's token", "POST", "/group-invitations/preview",
     lambda x: {"token": x}, ["body", "token"], False),
    ("group invitation acceptance's token", "POST", "/group-invitations/accept",
     lambda x: {"token": x}, ["body", "token"], True),
    ("a gathering's cover's type", "POST", f"/gatherings/{GID}/cover/upload",
     lambda x: {"content_type": x, "size_bytes": 10}, ["body", "content_type"], True),
    ("a group's cover's type", "POST", f"/groups/{GRP}/cover/upload",
     lambda x: {"content_type": x, "size_bytes": 10}, ["body", "content_type"], True),
]

# A query's text can carry a NUL (`%00`); a lone surrogate can't be written
# in a URL at all — percent-encoded, its bytes arrive as U+FFFD, which is
# text the database holds.
QUERY_FIELDS = [
    ("sign-in link's token", "/auth/verify", "token", False),
    ("email change link's token", "/auth/email-change/verify", "token", False),
    ("photo search", f"/gatherings/{GID}/media", "q", True),
]


def _records_hold(caplog, value: str) -> bool:
    for record in caplog.records:
        if record.name.startswith("httpx"):
            continue  # the test client's own request line, never the app's
        written = record.getMessage()
        if record.exc_info:
            written += logging.Formatter().formatException(record.exc_info)
        if value in written:
            return True
    return False


def _refused_at(response, loc, msg):
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert [entry["loc"] for entry in detail] == [loc], detail
    assert detail[0]["msg"] == msg, detail
    assert "input" not in detail[0]
    assert MARK not in response.text


def _as_a_browser_writes_it(body) -> bytes:
    """JSON as a browser's JSON.stringify writes it: a lone surrogate as its
    escape, in ASCII. httpx's own `json=` cannot encode one at all, so a test
    that used it would never reach the server."""
    return json.dumps(body, ensure_ascii=True).encode("ascii")


@pytest.mark.parametrize(
    "label, method, url, build, loc, signed_in",
    BODY_FIELDS,
    ids=[field[0] for field in BODY_FIELDS],
)
async def test_a_nul_or_half_an_emoji_in_a_body_field_is_refused_at_that_field(
    client, capsys, caplog, label, method, url, build, loc, signed_in
):
    caplog.set_level(logging.DEBUG)
    headers = await _signed_in_headers(client, capsys, "writer@example.com") if signed_in else {}
    for bad in (NUL, HALF_AN_EMOJI, LOW_HALF, FIRST_SURROGATE):
        caplog.clear()
        response = await client.request(
            method,
            url,
            content=_as_a_browser_writes_it(build(bad)),
            headers={**headers, "content-type": "application/json"},
        )
        _refused_at(response, loc, CHARACTER)
        assert not _records_hold(caplog, MARK), label


@pytest.mark.parametrize("label, url, name, signed_in", QUERY_FIELDS, ids=[q[0] for q in QUERY_FIELDS])
async def test_a_nul_in_a_query_is_refused_at_that_parameter(client, capsys, caplog, label, url, name, signed_in):
    caplog.set_level(logging.DEBUG)
    headers = await _signed_in_headers(client, capsys, "reader@example.com") if signed_in else {}
    caplog.clear()
    response = await client.get(f"{url}?{name}={MARK}%00tail", headers=headers)
    _refused_at(response, ["query", name], CHARACTER)
    assert not _records_hold(caplog, MARK), label


async def test_the_words_a_person_sent_are_kept_whole(client, capsys):
    """Refused or kept, never altered: an emoji whole, the code points either
    side of the surrogate range, and U+FFFD itself are saved as sent. A pin
    that holds before CK-107 too: it guards the rule against stripping."""
    headers = await _signed_in_headers(client, capsys, "writer@example.com")
    name = "Nana \U0001F600 ퟿ �"
    response = await client.request(
        "PATCH",
        "/me/profile",
        content=_as_a_browser_writes_it({"display_name": name}),
        headers={**headers, "content-type": "application/json"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["display_name"] == name


# --- instants -------------------------------------------------------------------------

LATE = "9999-12-31T23:59:59-23:59"  # past year 9999 in UTC
EARLY = "0001-01-01T00:00:00+23:59"  # before year 1 in UTC

INSTANT_FIELDS = [
    ("a new date's start", "POST", "/gatherings",
     lambda at: _gathering(occurrences=[{"starts_at": at}]), ["body", "occurrences", 0, "starts_at"]),
    ("a new date's end", "POST", "/gatherings",
     lambda at: _gathering(occurrences=[{"starts_at": STARTS, "ends_at": at}]), ["body", "occurrences", 0, "ends_at"]),
    ("an added date's start", "POST", f"/gatherings/{GID}/occurrences", lambda at: {"starts_at": at}, ["body", "starts_at"]),
    ("an added date's end", "POST", f"/gatherings/{GID}/occurrences",
     lambda at: {"starts_at": STARTS, "ends_at": at}, ["body", "ends_at"]),
    ("an edited start", "PATCH", f"/occurrences/{OID}", lambda at: {"starts_at": at}, ["body", "starts_at"]),
    ("an edited end", "PATCH", f"/occurrences/{OID}", lambda at: {"ends_at": at}, ["body", "ends_at"]),
]


@pytest.mark.parametrize("label, method, url, build, loc", INSTANT_FIELDS, ids=[f[0] for f in INSTANT_FIELDS])
async def test_an_instant_with_no_utc_instant_is_refused_at_its_field(client, capsys, caplog, label, method, url, build, loc):
    caplog.set_level(logging.DEBUG)
    headers = await _signed_in_headers(client, capsys, "host@example.com")
    for at in (LATE, EARLY):
        caplog.clear()
        response = await client.request(method, url, json=build(at), headers=headers)
        _refused_at(response, loc, INSTANT)
        assert not _records_hold(caplog, at[:10]), label


@pytest.mark.parametrize("path", ["/calendar", f"/groups/{GRP}/calendar"], ids=["my calendar", "a group's calendar"])
@pytest.mark.parametrize(
    "name, at, other",
    [("from", EARLY, "0001-01-20T00:00:00+00:00"), ("to", LATE, "9999-12-31T00:00:00+00:00")],
    ids=["from", "to"],
)
async def test_a_calendar_range_with_no_utc_instant_is_refused_at_its_end(client, capsys, path, name, at, other):
    headers = await _signed_in_headers(client, capsys, "reader@example.com")
    params = {"from": at, "to": other} if name == "from" else {"from": other, "to": at}
    response = await client.get(path, params=params, headers=headers)
    _refused_at(response, ["query", name], INSTANT)


async def test_any_date_with_a_utc_instant_is_kept_year_one_included(client, capsys):
    """The rule is only what can't be held, never a product's range. A pin
    that holds before CK-107 too."""
    headers = await _signed_in_headers(client, capsys, "host@example.com")
    for at in ("0001-01-01T00:00:00+00:00", "9999-12-31T23:59:59+00:00", "0001-01-02T00:00:00+23:59"):
        response = await client.post("/gatherings", json=_gathering(occurrences=[{"starts_at": at}]), headers=headers)
        assert response.status_code == 201, (at, response.text)


# --- the pin over every route ---------------------------------------------------------

# Fields that keep their OWN guard and words, and count as covered: the chat's
# (CK-102 and its fix-ups, `app/api/chat.py`), which came first — a message's
# body (`_no_nul` beneath its constraints), the page cursors `before` and
# `after` (decoded and refused by the chat as a 422 of its own), and the
# check's `since` (`_in_utc`, against `EARLIEST_INSTANT`).
CHAT_OWN = {
    ("/groups/{group_id}/chat", "payload.body"),
    ("/gatherings/{gathering_id}/chat", "payload.body"),
    ("/groups/{group_id}/chat", "before"),
    ("/gatherings/{gathering_id}/chat", "before"),
    ("/groups/{group_id}/chat", "after"),
    ("/gatherings/{gathering_id}/chat", "after"),
    ("/groups/{group_id}/chat", "since"),
    ("/gatherings/{gathering_id}/chat", "since"),
}
# Headers are outside the rule, and the pin does not walk them: an HTTP
# server refuses a NUL in a header before the app sees it (h11's
# field_value excludes \x00, as httptools does), and header bytes are
# decoded as Latin-1, which holds no surrogate.
KINDS = ("path_params", "query_params", "body_params")


def _routes(routes):
    for route in routes:
        original = getattr(route, "original_router", None)
        if original is not None:
            yield from _routes(original.routes)
        elif isinstance(route, APIRoute):
            yield route


def _guards(meta) -> set:
    found = set()
    for item in meta:
        if isinstance(item, (BeforeValidator, AfterValidator)):
            found.add(item.func)
    return found


def _leaves(annotation, path, meta, seen=()):
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        base, *more = typing.get_args(annotation)
        yield from _leaves(base, path, list(meta) + list(more), seen)
        return
    if origin is typing.Union or type(annotation).__name__ == "UnionType":
        for arg in typing.get_args(annotation):
            if arg is not type(None):
                yield from _leaves(arg, path, meta, seen)
        return
    if origin in (list, set, tuple, frozenset):
        for arg in typing.get_args(annotation):
            if arg is not Ellipsis:
                # A list's own constraints (a length) are the list's, never its items'.
                yield from _leaves(arg, path + ["[]"], [], seen)
        return
    if origin is dict:
        yield path, dict, meta
        return
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in seen:
            return
        for name, field in annotation.model_fields.items():
            yield from _leaves(field.annotation, path + [name], list(field.metadata), seen + (annotation,))
        return
    yield path, annotation, meta


def _is_instant(base) -> bool:
    import datetime as dt

    # pydantic's AwareDatetime is no subclass of datetime at run time.
    return base is AwareDatetime or (isinstance(base, type) and issubclass(base, dt.datetime))


def _walk(visit) -> None:
    for route in _routes(app.routes):
        def walk(dependant):
            for kind in KINDS:
                for param in getattr(dependant, kind):
                    info = param.field_info
                    for path, base, meta in _leaves(info.annotation, [param.name], list(info.metadata)):
                        visit(route, kind, path, base, meta)
            for sub in dependant.dependencies:
                walk(sub)

        walk(route.dependant)


def _unguarded() -> list[str]:
    missing = []

    def visit(route, kind, path, base, meta):
        dotted = ".".join(p for p in path if p != "[]")
        if (route.path, dotted) in CHAT_OWN:
            return
        name = f"{','.join(sorted(route.methods))} {route.path} {kind.split('_')[0]} {'.'.join(path)}"
        guards = _guards(meta)
        if base is str and refuse_unsavable not in guards:
            missing.append(name + " (text)")
        elif base is dict and refuse_unsavable_throughout not in guards:
            missing.append(name + " (a whole document)")
        elif _is_instant(base) and refuse_unholdable not in guards:
            missing.append(name + " (an instant)")

    _walk(visit)
    return missing


def test_every_text_document_and_instant_a_route_takes_carries_its_rule():
    """Every `str` a route takes in a body, a query or a path, at any depth,
    carries `refuse_unsavable`; every whole JSON document
    `refuse_unsavable_throughout`; every `datetime` `refuse_unholdable` — but
    the chat's own, listed above with their reason. A new field fails here by
    name until it carries its rule."""
    missing = _unguarded()
    assert missing == [], "unguarded:\n" + "\n".join(missing)


def test_the_pin_walks_the_fields_it_must():
    """The walk reaches what it must, so an empty list above means covered,
    never unwalked: a list's items, a nested model's fields, a query, a whole
    document and an instant. Holds before CK-107 too, by design."""
    seen = set()
    _walk(lambda route, kind, path, base, meta: seen.add((route.path, ".".join(path))))
    for expected in [
        ("/occurrences/{occurrence_id}/rsvp", "body.companions.[]"),
        ("/gatherings", "body.occurrences.[].location"),
        ("/gatherings/{gathering_id}/media", "q"),
        ("/auth/passkey/complete", "body.credential"),
        ("/calendar", "start"),
        ("/occurrences/{occurrence_id}", "body.starts_at"),
        ("/media/{media_id}", "body.tags.[]"),
    ]:
        assert expected in seen, expected

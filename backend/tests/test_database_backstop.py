"""The backstop: a database error that escapes a route (CK-107).

A route's own `except IntegrityError` still catches first; this sees only
what escapes, and after CK-107 nothing known does. Until CK-107 an escaped
error was uvicorn's 500, written OUTSIDE the CORS middleware (so a browser
read it as a network failure), and its traceback printed the driver's
words — a UNIQUE's `DETAIL: Key (email)=(…)`, a CHECK's failing row with an
invitee's address in it, a DataError's forty characters of what was typed.
Now it is a 500 with a fixed body, inside CORS, and ONE ERROR line on
`covey-keep.database` naming the error's class, the driver's class, its
SQLSTATE, the constraint, the method and the route's TEMPLATE — never the
error's text, its DETAIL, its parameters, the body, the query or the path.

The error is REAL, never built by hand: a second session runs a statement
the database refuses, at one of the route's own statements (`_stage`), and
the error it raises escapes from inside the route."""

import ast
import logging
from pathlib import Path

from sqlalchemy import text, update

from app.config import settings
from app.models import Person
from tests.test_gatherings import _signed_in_headers
from tests.test_group_membership import _cast
from tests.test_race_backstops import _stage

APP_DIR = Path(__file__).resolve().parent.parent / "app"
ORIGIN = settings.allowed_origins_list[0]
# Joined at run time, so this file's own source lines in a traceback can't
# read as a leak.
TAKEN = "".join(["zz", "taken", "address", "@", "example.com"])
TYPED = "".join(["zz", "typed", "words"])
FIXED = {"detail": "Internal Server Error"}


def _first_statement(statement) -> bool:
    """The route's first statement — its session's read, inside the route,
    where the request's route is already known."""
    return True


def _records(caplog) -> list[logging.LogRecord]:
    return list(caplog.records)


def _written(record: logging.LogRecord) -> str:
    out = record.getMessage()
    if record.exc_info:
        out += logging.Formatter().formatException(record.exc_info)
    return out


async def test_a_unique_violation_escaping_a_route_is_a_fixed_500_inside_cors_with_one_line(
    client, capsys, db_session_factory, monkeypatch, caplog
):
    cast = await _cast(client, capsys, db_session_factory)
    await _signed_in_headers(client, capsys, TAKEN)
    await _signed_in_headers(client, capsys, "other@example.com")

    async def refused() -> None:
        # The driver's DETAIL names the address: `Key (email)=(…) already exists.`
        async with db_session_factory() as db:
            await db.execute(update(Person).where(Person.email == "other@example.com").values(email=TAKEN))

    staged = _stage(monkeypatch, when=_first_statement, competitor=refused)
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    response = await client.patch(
        f"/groups/{cast.group_id}?{TYPED}=1",
        json={"name": TYPED},
        headers={**cast.admin, "origin": ORIGIN},
    )
    assert staged["fired"], "the error was not staged — the hook never fired"
    assert response.status_code == 500
    assert response.json() == FIXED
    assert response.headers["access-control-allow-origin"] == ORIGIN
    lines = [r for r in _records(caplog) if r.name.startswith("covey-keep") and r.levelno >= logging.ERROR]
    assert len(lines) == 1, [r.getMessage() for r in lines]
    line = lines[0]
    assert line.name == "covey-keep.database"
    assert line.levelno == logging.ERROR
    assert line.exc_info is None
    assert line.getMessage() == (
        "a database error escaped a route: IntegrityError (UniqueViolationError) "
        "sqlstate=23505 constraint=uq_people_email PATCH /groups/{group_id}"
    )
    for record in _records(caplog):
        written = _written(record)
        for never in (TAKEN, TYPED, "DETAIL", "Key (", cast.group_id):
            if record.name.startswith("httpx"):
                continue  # the test client's own request line, never the app's
            assert never not in written, (record.name, never)


async def test_an_error_with_no_constraint_names_none(client, capsys, db_session_factory, monkeypatch, caplog):
    cast = await _cast(client, capsys, db_session_factory)

    async def refused() -> None:
        # PostgreSQL's text holds no NUL: a DataError naming no constraint.
        async with db_session_factory() as db:
            await db.execute(text("SELECT CAST(:value AS text)"), {"value": TYPED + "\x00"})

    staged = _stage(monkeypatch, when=_first_statement, competitor=refused)
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    response = await client.get(f"/groups/{cast.group_id}", headers=cast.admin)
    assert staged["fired"], "the error was not staged — the hook never fired"
    assert response.status_code == 500
    assert response.json() == FIXED
    lines = [r for r in _records(caplog) if r.name == "covey-keep.database"]
    assert [r.getMessage() for r in lines] == [
        "a database error escaped a route: DBAPIError (CharacterNotInRepertoireError) "
        "sqlstate=22021 constraint=- GET /groups/{group_id}"
    ]
    assert not any(TYPED in _written(r) for r in _records(caplog) if not r.name.startswith("httpx"))


def test_the_backstop_is_its_own_module_and_refusals_still_has_nothing_to_log_with():
    """The backstop logs and the refusal never does, so they are two modules:
    `app/refusals.py` imports no logger (pinned in `test_refusals.py` too),
    and `app/main.py` registers both."""
    main = (APP_DIR / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(main)
    registered = [
        ast.unparse(node.args[0]) + " -> " + ast.unparse(node.args[1])
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "add_exception_handler"
    ]
    assert registered == [
        "RequestValidationError -> refuse_without_the_value",
        "DBAPIError -> answer_a_database_error",
    ]
    refusals = ast.parse((APP_DIR / "refusals.py").read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(refusals) if isinstance(n, ast.Name)}
    assert "logging" not in names and "logger" not in names

"""The backstop: a database error that escapes a route (CK-107).

A route's own `except IntegrityError` catches first; this is registered in
`app/main.py` for whatever escapes. Before CK-107 that was uvicorn's 500,
written outside the CORS middleware, and its traceback printed the driver's
words: a UNIQUE's `DETAIL` naming the address, a CHECK's failing row with an
invitee's address and a token's hash in it, a DataError's forty characters of
what a person typed. Every escape CK-107 knew of is closed at its route; this
is what the next one meets.

It answers 500 with a FIXED body, holding nothing from the error, from inside
the CORS middleware (an exception handler for a class, not for 500, runs in
Starlette's ExceptionMiddleware), so a browser reads it as any 500.

It writes ONE ERROR line on `covey-keep.database`, and turning a line on is a
data-handling act (the CK-73.1 Gotcha), so its every field is named here:
  - the SQLAlchemy exception's class (`IntegrityError`, `DataError`, …);
  - the driver's exception class (`UniqueViolationError`, …);
  - the SQLSTATE, five characters PostgreSQL defines;
  - the constraint's name where the driver gives one, else `-`: a name from
    the schema, never data;
  - the request's method;
  - the route's TEMPLATE (`/groups/{group_id}`), never the path, which
    carries ids.
NEVER the exception's text or `str()`, its `DETAIL`, its statement, its
parameters, the body, the query, the path or a header — and no `exc_info`,
since a traceback is all of those. A class name, a code and a constraint name
come from the code and the schema; nothing in them came from a request.

`app/refusals.py` stays a separate module with nothing to log with: a 422 is
an answer, never an incident."""

import logging

from fastapi import Request, Response
from sqlalchemy.exc import DBAPIError

logger = logging.getLogger("covey-keep.database")

FIXED_BODY = b'{"detail":"Internal Server Error"}'


def _driver_error(exc: DBAPIError) -> BaseException | None:
    """asyncpg's own exception: SQLAlchemy's adapter wraps it as `orig`, and
    the adapter's exception holds asyncpg's as its cause."""
    orig = exc.orig
    return getattr(orig, "__cause__", None) or orig


def _field(value: object) -> str:
    """A field's value as one token: only a str of letters, digits and
    underscores is written as it is; anything else is `-`. The fields are a
    code and a schema name, so nothing real is lost, and a value that is
    somehow not one can never carry text into the line."""
    if isinstance(value, str) and value and value.replace("_", "").isalnum() and value.isascii():
        return value
    return "-"


async def answer_a_database_error(request: Request, exc: DBAPIError) -> Response:
    driver = _driver_error(exc)
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    logger.error(
        "a database error escaped a route: %s (%s) sqlstate=%s constraint=%s %s %s",
        type(exc).__name__,
        type(driver).__name__ if driver is not None else "-",
        _field(getattr(exc.orig, "sqlstate", None)),
        _field(getattr(driver, "constraint_name", None)),
        _field(request.method),
        template if isinstance(template, str) else "-",
    )
    return Response(content=FIXED_BODY, status_code=500, media_type="application/json")

"""What a request may carry: text the database can hold, and instants it can
hold (CK-107).

PostgreSQL's text holds neither a NUL nor half of a UTF-16 pair: a NUL is
refused by the server, and a lone surrogate (U+D800 to U+DFFF — what is left
of an emoji cut in the middle) cannot even be encoded to send, and asyncpg's
error for it prints up to forty characters of the value. Both reached the
database from every text field outside the chat until CK-107, as a 500. An
instant whose offset carries it past year 9999 or before year 1 when turned
into UTC cannot be turned at all, and was a 500 too.

So every `str` a route takes, in a body, a query or a path, at any depth, is
`Text` (or carries `refuse_unsavable` in its own annotation), and every
`datetime` is `Instant` or `AwareInstant` — pinned over every route by
`tests/test_text_and_instants.py`. Each is refused AT ITS FIELD, a 422 with
the approved words, written by `app/refusals.py` without the value; nothing
is stripped, replaced or normalised: the words a person sent are kept or
refused, never altered. The chat's own fields keep their own validators and
words (`app/api/chat.py`), which came first.

The rule is only what cannot be held — never a product's range: any date a
person can pick that has a UTC instant is kept, year 1 included.

This module names no logger, and nothing here may log: a refused value is
the very thing that must not reach a record."""

import re
from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import AfterValidator, AwareDatetime, BeforeValidator

# THE WORDS (Steven, 2026-12-02), each a field's message. The screens' one
# mapper strips pydantic's "Value error, " prefix, so a person reads these.
CHARACTER_REFUSED = "This has a character that can't be saved. Try typing it again."
INSTANT_REFUSED = "That date can't be saved."

# A NUL, or any code point of the surrogate range, U+D800 to U+DFFF inclusive.
UNSAVABLE = re.compile("[\x00\ud800-\udfff]")


def refuse_unsavable(value: Any) -> Any:
    """A str holding a NUL or a lone surrogate is refused; anything else
    passes untouched, to the field's own type and validators. Runs BEFORE
    them, so a constrained field answers these words, not pydantic's own
    message for a surrogate."""
    if isinstance(value, str) and UNSAVABLE.search(value):
        raise ValueError(CHARACTER_REFUSED)
    return value


def refuse_unsavable_throughout(value: Any) -> Any:
    """`refuse_unsavable` over every key and value of a JSON document, at any
    depth — for a field taken as a whole dict (a passkey's credential), whose
    strings reach the database too."""
    if isinstance(value, dict):
        for key, item in value.items():
            refuse_unsavable(key)
            refuse_unsavable_throughout(item)
    elif isinstance(value, list):
        for item in value:
            refuse_unsavable_throughout(item)
    else:
        refuse_unsavable(value)
    return value


def refuse_unholdable(value: datetime) -> datetime:
    """An instant with an offset that has no UTC instant (its conversion
    overflows) is refused. A naive one passes to its route's own rule."""
    if value.tzinfo is not None:
        try:
            value.astimezone(timezone.utc)
        except OverflowError:
            raise ValueError(INSTANT_REFUSED) from None
    return value


Text = Annotated[str, BeforeValidator(refuse_unsavable)]
SavableJson = Annotated[dict, BeforeValidator(refuse_unsavable_throughout)]
Instant = Annotated[datetime, AfterValidator(refuse_unholdable)]
AwareInstant = Annotated[AwareDatetime, AfterValidator(refuse_unholdable)]

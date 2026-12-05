"""How many download links each person has had in the last hour (CK-110;
Steven's answer Q2 of 2026-12-04).

A cost guard on the full-size copy, which sits on Infrequent Access and is
billed per retrieval: `POST /gatherings/{id}/media/downloads` asks `take`
before it mints anything, and a person past `DOWNLOAD_LINKS_PER_HOUR` in the
last `DOWNLOAD_WINDOW` is refused with nothing minted. At about 1.1 MB a
photograph for all three copies together, the most one person can pull is
about a gigabyte an hour. The number caps links MINTED, not fetches: a link
can be fetched again during its PRESIGN_TTL, and that damage is cents too.

IN MEMORY, AND NOWHERE ELSE — the `chat_typing.py` shape: for each person the
instants of the links minted in the last hour and how many each time, and
nothing else; never a row, a log line, a file or a response. The API runs one
process (`render.yaml`), so one store is every request's; a restart empties
it, which a cost guard can bear.

THE CHECK AND THE RECORD ARE ONE STEP: `take` reads the count and records the
new links with no `await` between them, so two requests at once cannot both
pass — the event loop runs one of them to the end of `take` first. A request
the limit refuses records nothing.

The standard library only, and no logger. Every caller reaches the store as
`download_limit.store`, so a test can stand its own clock in its place.
"""

import time
from collections import deque
from typing import Callable
from uuid import UUID

# Steven's number (Q2): enough for a 600-photo gathering in one go.
DOWNLOAD_LINKS_PER_HOUR = 1000
# The window, in seconds of the process's monotonic clock.
DOWNLOAD_WINDOW = 3600.0


class DownloadLimit:
    """People, to the (instant, count) of each request of theirs that passed
    in the last hour, oldest first. The clock is the process's monotonic one:
    never the device's, and never a wall clock that can be set back."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, per_hour: int = DOWNLOAD_LINKS_PER_HOUR):
        self._clock = clock
        self._per_hour = per_hour
        self._people: dict[UUID, deque[tuple[float, int]]] = {}

    def _recent(self, person_id: UUID, now: float) -> int:
        """Forget this person's records an hour old or older; the count left."""
        records = self._people.get(person_id)
        if records is None:
            return 0
        while records and now - records[0][0] >= DOWNLOAD_WINDOW:
            records.popleft()
        if not records:
            del self._people[person_id]
            return 0
        return sum(count for _, count in records)

    def take(self, person_id: UUID, count: int) -> bool:
        """Whether `count` more links fit this person's hour — recorded only
        when they do, in the same step as the check."""
        now = self._clock()
        if self._recent(person_id, now) + count > self._per_hour:
            return False
        self._people.setdefault(person_id, deque()).append((now, count))
        return True

    def held(self, person_id: UUID) -> int:
        """How many links this person has had in the last hour."""
        return self._recent(person_id, self._clock())

    def people(self) -> int:
        """How many people have a link in the last hour."""
        now = self._clock()
        for person_id in list(self._people):
            self._recent(person_id, now)
        return len(self._people)


store = DownloadLimit()

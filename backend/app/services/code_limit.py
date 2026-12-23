"""How many wrong sign-in codes have been tried for each address in the last
day (CK-115; Steven's approval of 2026-12-22).

A code is six digits. Five tries a code (`magic_link_tokens.code_attempts`) and
five emails in 15 minutes would still let someone who keeps at it guess 2,400
times a day at one address, about a 7% chance in a month. Ten wrong codes a day
for an address makes it about 0.4% in a year. Past `WRONG_CODES_PER_DAY` in the
last `CODE_DAY`, every code for the address is refused, a right one too, and
the link in the same email still works.

IN MEMORY, AND NOWHERE ELSE — the `download_limit.py` shape: the instants of
the wrong codes, each beside a HASH of the address it was tried for, and
nothing else; never the address, never a code, never a row, a log line, a file
or a response. An address nobody holds is counted the same way, so the limit
says nothing about who has an account. The API runs one process
(`render.yaml`), so one store is every request's; a restart empties it, and the
limits in the table — five tries a code, five emails an address — still stand.

THE CHECK AND THE RECORD ARE ONE STEP: `take` reads the count and records the
wrong code with no `await` between them, so of requests at once the event loop
runs one to the end of `take` before the next begins. They are bounded twice:
each has already taken one of its code's five tries in the table, committed
before anything was compared (`api/auth.py::verify_code`), and here the one that
finds ten already recorded is refused, whatever it compared — so no number of
requests at once has more than ten codes for an address answered as wrong in a
day, or a right one accepted after the tenth.

IT CANNOT GROW WITHOUT END: every wrong code sits in one queue, oldest first,
and each `take` drops the ones past their day, so what is held is one day's
wrong codes and no address outlives them.

The standard library only, and no logger. Every caller reaches the store as
`code_limit.store`, so a test can stand its own clock in its place.
"""

import hashlib
import time
from collections import Counter, deque
from typing import Callable

WRONG_CODES_PER_DAY = 10
# The window, in seconds of the process's monotonic clock.
CODE_DAY = 24 * 60 * 60.0


def _key(address: str) -> bytes:
    return hashlib.sha256(address.encode()).digest()


class CodeLimit:
    """Every wrong code of the last day as (instant, the address's hash),
    oldest first, and how many each hash has. The clock is the process's
    monotonic one, which can't be set back."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, per_day: int = WRONG_CODES_PER_DAY):
        self._clock = clock
        self._per_day = per_day
        self._tried: deque[tuple[float, bytes]] = deque()
        self._counts: Counter[bytes] = Counter()

    def _forget(self, now: float) -> None:
        """Drop every wrong code a day old or older."""
        while self._tried and now - self._tried[0][0] >= CODE_DAY:
            _, key = self._tried.popleft()
            self._counts[key] -= 1
            if not self._counts[key]:
                del self._counts[key]

    def take(self, address: str, *, right: bool) -> bool:
        """Whether this code may be answered for what it is: False once the
        address has its day's wrong codes, right or wrong alike and with
        nothing recorded. Otherwise a wrong one is recorded, in the same step
        as the check."""
        now = self._clock()
        self._forget(now)
        key = _key(address)
        if self._counts[key] >= self._per_day:
            return False
        if not right:
            self._tried.append((now, key))
            self._counts[key] += 1
        return True

    def held(self, address: str) -> int:
        """How many wrong codes this address has in the last day."""
        self._forget(self._clock())
        return self._counts[_key(address)]

    def addresses(self) -> int:
        """How many addresses have a wrong code in the last day."""
        self._forget(self._clock())
        return len(self._counts)


store = CodeLimit()

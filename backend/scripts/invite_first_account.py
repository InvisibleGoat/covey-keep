"""Invite the first account (CK-111; Steven's answer to Q1, (a), 2026-12-05).

CoveyKeep is open by invitation, and on a new deploy nobody can invite
anybody: there is no account yet. This script writes the one invitation that
lets the first person in. It asks for the address, normalizes it as sign-in
does, shows it back, and asks for a y before it writes anything.

It writes ONE row of `account_invitations`: the address and when it runs out,
INVITATION_TTL (7 days) from now. No email is sent and no token is made: the
person opens the sign-in page, asks for a link with that address, and their
agreement to the terms is recorded as everyone's is. Signing up spends the
invitation.

It REFUSES, writing nothing, for:
  - a reserved test address (example.com and the rest), which needs no
    invitation and must never be the first account;
  - no usable address;
  - any answer but y;
  - a deploy where a real account already exists: any person not anonymized
    whose address is not reserved. From then on people are invited from
    inside the product, and this script has nothing to do;
  - an address that already has a live invitation waiting (it says when that
    one runs out).

Run it where the API's settings live, against the database you mean:

    Render dashboard -> covey-keep-api -> Shell
    cd ~/project/src/backend && python scripts/invite_first_account.py

It takes nothing on the command line, prints nothing secret (never the
database's address, never a key) and writes no log line.

Exit code: 0 if the invitation was written, 2 if the script refused, 1 if it
failed.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

try:
    # Importing app.config constructs the settings singleton, so the API's
    # environment must be present, DATABASE_URL among it.
    from sqlalchemy import select, text

    from app.api.deps import normalize_email
    from app.api.invitations import INVITATION_TTL
    from app.brand import PRODUCT_NAME
    from app.db import async_session_factory
    from app.models import AccountInvitation, Person
    from app.services.email import is_reserved_address
except Exception as exc:  # pragma: no cover - operator-facing guidance
    fields = ""
    if hasattr(exc, "errors"):
        try:
            fields = ", ".join(".".join(str(part) for part in err["loc"]) for err in exc.errors())
        except Exception:  # noqa: BLE001 - the field names are a courtesy
            fields = ""
    raise SystemExit(
        f"Could not load the settings ({exc.__class__.__name__}"
        + (f": {fields}" if fields else "")
        + "). Run it on covey-keep-api, where the API's settings are set."
    )

OK, FAILED, REFUSED = 0, 1, 2


def _day(instant: datetime) -> str:
    return instant.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


async def run(ask: Callable[[str], str] = input, session_factory=async_session_factory) -> int:
    # ASCII-only output, as the other operator scripts: a Windows console
    # under cp1252 must not fail the script for cosmetic reasons.
    print(f"{PRODUCT_NAME}: invite the first account")
    typed = ask("The first person's email address: ")
    try:
        address = normalize_email(typed or "")
    except ValueError:
        print("  refused: that is no usable address. Nothing was written.")
        return REFUSED
    if is_reserved_address(address):
        print(
            "  refused: that is a reserved test address, which needs no invitation "
            "and can't be the first account. Nothing was written."
        )
        return REFUSED

    print(f"  The invitation would be for: {address}")
    answer = ask("Write it? Type y to write it, anything else to stop: ")
    if (answer or "").strip().lower() != "y":
        print("  refused: not confirmed. Nothing was written.")
        return REFUSED

    async with session_factory() as db:
        # Two runs at once take turns, so neither writes past the other's check.
        await db.execute(text("LOCK TABLE account_invitations IN SHARE ROW EXCLUSIVE MODE"))
        now = datetime.now(timezone.utc)

        emails = (
            await db.scalars(
                select(Person.email).where(Person.anonymized_at.is_(None), Person.email.is_not(None))
            )
        ).all()
        if any(not is_reserved_address(email) for email in emails):
            print(
                "  refused: a real account already exists on this deploy, so people are "
                "invited from inside the product. Nothing was written."
            )
            await db.rollback()
            return REFUSED

        waiting = await db.scalar(
            select(AccountInvitation.expires_at)
            .where(
                AccountInvitation.destination == address,
                AccountInvitation.consumed_at.is_(None),
                AccountInvitation.expires_at > now,
            )
            .order_by(AccountInvitation.expires_at.desc())
            .limit(1)
        )
        if waiting is not None:
            print(
                f"  refused: an invitation is already waiting for that address; it runs "
                f"out {_day(waiting)}. Nothing was written."
            )
            await db.rollback()
            return REFUSED

        expires_at = now + INVITATION_TTL
        db.add(AccountInvitation(destination=address, expires_at=expires_at))
        await db.commit()

    days = INVITATION_TTL.days
    print(f"  Written: an invitation for {address}, until {_day(expires_at)}.")
    print(
        f"  Next: within {days} days, that person opens {PRODUCT_NAME}'s sign-in page, "
        "types this address and asks for a sign-in link. Signing up spends the invitation."
    )
    return OK


def main() -> int:
    try:
        return asyncio.run(run())
    except (KeyboardInterrupt, EOFError):
        print("\n  refused: stopped. Nothing was written.")
        return REFUSED
    except Exception as exc:  # noqa: BLE001 - the class alone; never its text
        print(f"  failed: {exc.__class__.__name__}. Nothing was written.")
        return FAILED


if __name__ == "__main__":
    raise SystemExit(main())

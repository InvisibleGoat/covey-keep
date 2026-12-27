"""Deleting an account: the contract, in one place (CK-109, moved unchanged
from `api/profile.py::delete_account`, where it stood from CK-8).

Account deletion is anonymization (CK-8, decision record 2026-08-19).
Identity and auth material are destroyed; contributions stay where they
are, attributed to the anonymized row — cascade deletion would let any
member hollow out every group they ever contributed to. Irreversibility is
a requirement: nothing derived from the old address (hash, fingerprint)
may be stored anywhere. `tos_acceptances` is deliberately retained — the
audit record of contract formation, now pointing at a row with no PII.

Two functions, called in this order by the one route that deletes an
account today, `POST /auth/account-deletion/confirm` (api/auth.py), and by
whatever caller comes next — the inactivity closure reuses this contract
and nothing else (the content-removal record's §5 banner):

- `close_billing` — THE DELETION CONTRACT'S FIRST OUTBOUND CALL (CK-73;
  paid-tiers record §8), before anything is written;
- `delete_account` — every write, in the caller's transaction. It never
  commits: the caller's one commit lands the whole deletion, or nothing.

No logger: nothing here writes a line, and no address or name reaches one.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AccountDeletionRequest,
    AccountInvitation,
    BillingCustomer,
    EmailChangeRequest,
    MagicLinkToken,
    Person,
    Session,
    Subscription,
    WebauthnChallenge,
    WebauthnCredential,
)
from app.services import billing
from app.services.alert_devices import forget_alerts
from app.services.chat_reading import forget_in_every_chat
from app.services.chat_timeline import note_shown_again_by_leaving
from app.services.groups import lapse_group_roles
from app.services.keeping import lapse_kept_statuses

# The neutral historical label an anonymized person's contributions are
# attributed to (decision record 2026-08-19). Deliberately lowercase — it
# reads as a description in "shared by a former member", not as a name.
ANONYMIZED_DISPLAY_NAME = "a former member"


async def close_billing(db: AsyncSession, person: Person) -> None:
    """Stripe first (CK-73; paid-tiers record §8). An account that has a
    Stripe customer has its customer DELETED at Stripe — which cancels its
    subscriptions at once (services/billing.py's citation) — BEFORE the
    anonymization transaction opens. If Stripe cannot be reached, or refuses
    for any reason but "already gone", `billing.ProviderError` propagates and
    the caller refuses the deletion with a 503 with NOTHING written: a person
    must never be left deleted on our side and still billed on Stripe's. The
    order is the safe one — if Stripe succeeded and the transaction then
    failed, a retry finds the customer gone (`resource_missing`, a success)
    and completes. Read-only on our side until it answers."""
    customer = await db.scalar(
        select(BillingCustomer).where(BillingCustomer.account_id == person.account_id)
    )
    if customer is not None:
        await billing.close_customer(customer.provider_customer_id)


async def delete_account(
    db: AsyncSession,
    person: Person,
    now: datetime,
    *,
    keep_request_id: Optional[UUID] = None,
) -> None:
    """Every write of the deletion, in the caller's transaction, after
    `close_billing` has answered. `keep_request_id` is the deletion link the
    caller consumed, which stays until the reaper takes it (CK-109)."""
    old_email = person.email

    person.email = None
    person.display_name = ANONYMIZED_DISPLAY_NAME
    person.timezone = None
    person.anonymized_at = now
    person.updated_at = now

    # Hard-delete (not revoke) every piece of auth material: all email-change
    # requests (their rows carry unverified addresses — leaving them behind
    # would be retained PII after a promised erasure, CK-9), all sessions —
    # every device, not just this one — and any magic-link tokens for the old
    # address, consumed or not, since their rows carry the address itself.
    # Requests go first: their requested_session_id FK references sessions.
    await db.execute(
        delete(EmailChangeRequest).where(EmailChangeRequest.person_id == person.id)
    )
    await db.execute(delete(Session).where(Session.person_id == person.id))
    if old_email is not None:
        await db.execute(delete(MagicLinkToken).where(MagicLinkToken.email == old_email))
        # The first account's invitation (CK-111) carries the address too,
        # spent or not: it goes now, never left for the reaper's week.
        await db.execute(
            delete(AccountInvitation).where(AccountInvitation.destination == old_email)
        )
    # Passkeys too (CK-10): a credential outliving the account it
    # authenticates is worse than orphaned PII, and pending enrolment
    # challenges go with it. (Sign-in challenges have person_id NULL, belong
    # to no one, and die by TTL — nothing of this person's is in them.)
    await db.execute(
        delete(WebauthnCredential).where(WebauthnCredential.person_id == person.id)
    )
    await db.execute(
        delete(WebauthnChallenge).where(WebauthnChallenge.person_id == person.id)
    )
    # Keeping, hosting and co-hosting lapse (services/keeping.py::
    # lapse_kept_statuses — CK-13, against the keeper column since CK-49b):
    # host is relinquished everywhere; the keeper column goes NULL on every
    # gathering and group the account kept, each non-memorial gathering
    # stamped `last_keeper_left_at` as an unkeep stamps it; and the account's
    # co-host rows are deleted (CK-68). An anonymized account keeps, hosts
    # and co-hosts nothing. (The accounts row itself is retained: it carries
    # no PII, and the person's gatherings and contributions still reference
    # it.)
    await lapse_kept_statuses(db, person.account_id, now=now)
    # The person's group roles lapse (CK-45, succession since CK-75;
    # services/groups.py): a former member administers nothing — on each
    # group this person administered the longest-serving co-admin becomes
    # the admin, or `admin_person_id` goes NULL where there is none; the
    # person's co-admin rows and OPEN join requests are deleted; memberships
    # RETAINED, attributed to the anonymized row like every contribution
    # (the retired `backup_admin_person_id` was dropped at 0034, CK-77 —
    # nothing ever set it). A PERSON fact, beside
    # the account-spine lapse above — the two are keyed on different ids
    # on purpose.
    await lapse_group_roles(db, person.id)
    # What the person kept in their chats (CK-104; services/chat_reading.py):
    # how far they had read in each, and the reactions they left, whose
    # messages are stamped so an open chat drops them at its next check.
    # Deleted, not retained: a reaction has no words to keep, and its name
    # is gone; the messages themselves stay, under *a former member*.
    await forget_in_every_chat(db, person.id)
    # Their devices' addresses, what they chose to be told of, and the chats
    # they muted (CK-119): deleted outright. The devices went with the
    # sessions above; asked for again, so this list says all it deletes.
    await forget_alerts(db, person.id)
    # A gathering hidden from this person alone is hidden from nobody now
    # (CK-117): the group's chat shows what is said there from here on.
    await note_shown_again_by_leaving(db, person.id)
    # The billing rows (CK-73): Stripe's customer is already gone
    # (close_billing), so the ids here name nothing and the rows describe
    # nobody — deleted, not retained (no billing row survives an account's
    # deletion; verifier-asserted). Subscriptions first: nothing references
    # them, and the order reads as the dependency would.
    await db.execute(delete(Subscription).where(Subscription.account_id == person.account_id))
    await db.execute(
        delete(BillingCustomer).where(BillingCustomer.account_id == person.account_id)
    )
    # The person's deletion links (CK-109): every one but the link this
    # deletion consumed, which stays until the reaper takes it — it names an
    # anonymized person and nothing else, and it is what lets a second
    # opening say the account is already deleted. A waiting link for a
    # deleted account would be a link to nothing (verifier-asserted).
    leftover = delete(AccountDeletionRequest).where(AccountDeletionRequest.person_id == person.id)
    if keep_request_id is not None:
        leftover = leftover.where(AccountDeletionRequest.id != keep_request_id)
    await db.execute(leftover)

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, LargeBinary, Text, func, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_col, uuid_pk


class MagicLinkToken(Base):
    """One sign-in request, answered by a link or by a 6-digit code, whichever
    is used first (CK-115), and once. Only the link token's SHA-256 hash and a
    keyed hash of the code are stored — both exist solely in the email (or the
    console's print of it)."""

    __tablename__ = "magic_link_tokens"

    id: Mapped[UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_ip: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    # The ToS version the requester affirmatively accepted on the sign-in form.
    # NULL only on pre-CK-6 rows, which recorded no consent — verify refuses to
    # create an account from a NULL-version token.
    tos_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # THE GROUP LINK that admitted a new address (CK-111; migration 0042):
    # its ID, NEVER ITS TOKEN — the token is a bearer credential that is never
    # stored (models/group.py::GroupLink), and verify needs only to ask again
    # whether that link is still live. Set only for an address with no
    # account, no live invitation and not reserved, which arrived through a
    # live link; NULL on every other row. SET NULL on delete, because the
    # reaper takes links (an hour past their expiry) and a sign-in row
    # outlives nothing it needs: a row whose link is gone admits nobody.
    group_link_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("group_links.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # THE CODE (CK-115; migration 0044): security.py::sign_in_code_hash, keyed
    # by the session secret over this row's id and the code — never the code,
    # and never a plain hash of six digits. NULL on a row made before 0044,
    # which has no code and answers as one that has run out.
    code_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # The tries taken at the code, a right one's included: taken by a guarded
    # UPDATE and committed BEFORE the comparison, five at most
    # (api/auth.py::MAX_CODE_ATTEMPTS). The link never reads it (Q1 (a)).
    code_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = created_at_col()


class AccountInvitation(Base):
    """The first account's invitation (CK-111; Steven's answer to Q1, (a),
    2026-12-05; migration 0042). One address the operator typed into
    `scripts/invite_first_account.py` — the ONLY writer — and when it runs out.
    No inviter (no person exists to invite), no IP, and no token (no email is
    sent: the person asks for a sign-in link the usual way, and their
    agreement to the terms is recorded as everyone's is). Sign-in reads it as
    a third live invitation (api/auth.py::_live_invitation); verify stamps
    every live one for the address spent in the transaction that makes the
    person. Ephemeral: reaped by `expires_at` past PURGE_GRACE from
    `request-link`, its spent row too; deleting the account it made deletes
    it at once."""

    __tablename__ = "account_invitations"

    id: Mapped[UUID] = uuid_pk()
    # Through normalize_email, as every stored address is.
    destination: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class EmailChangeRequest(Base):
    """One requested sign-in-address change (CK-9). Mirrors MagicLinkToken's
    conventions: only the SHA-256 hash is stored — the raw token exists solely
    in the link emailed to the NEW address, because controlling that inbox is
    the entire proof. A row exists for every request, including requests for an
    address that was already taken (where no link is ever sent): the rows feed
    the per-person rate limit, which must not diverge between the two cases —
    that divergence would be the enumeration oracle wearing a 429."""

    __tablename__ = "email_change_requests"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    # The session that made the request. Verification revokes every OTHER
    # session (email is the credential; a change must not leave old sessions
    # alive) — this column is how the device that asked stays signed in.
    requested_session_id: Mapped[UUID] = mapped_column(ForeignKey("sessions.id"), nullable=False)
    new_email: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_ip: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class AccountDeletionRequest(Base):
    """One asked-for account deletion (CK-109). The link goes to the
    account's OWN address, its raw token in the URL fragment of a frontend
    page; only the SHA-256 hash is stored. The account is deleted only when
    the person presses Delete my account on that page, whose POST consumes
    the row in the deletion's own transaction (services/account_deletion.py).

    Deliberately NO address column, NO IP and NO session: the per-person rate
    limit counts rows by `created_at`, and the proof is the inbox, so nothing
    else is needed (database-schema decision 57). Ephemeral: reaped by
    `expires_at` past PURGE_GRACE (services/retention.py), its consumed row
    too — which names an anonymized person and nothing else, and is what lets
    a second opening say the account is already deleted."""

    __tablename__ = "account_deletion_requests"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class Session(Base):
    """A trusted-device session: 90 days, sliding — pushed forward on use, at
    most daily — and never past 365 days from `issued_at` (api/deps.py,
    CK-9). The JWT carries this row's id as
    `sid`; the row is what makes the JWT revocable — a valid signature alone is
    never sufficient."""

    __tablename__ = "sessions"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class WebauthnCredential(Base):
    """One enrolled passkey (CK-10). What is stored is the PUBLIC half of the
    credential plus its identifier — never a biometric; those never leave the
    person's authenticator. `nickname` is user-supplied text that will name a
    device: personal data, never logged. Hard-deleted on account deletion — a
    credential outliving the account it authenticates is worse than orphaned
    PII."""

    __tablename__ = "webauthn_credentials"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    # base64url of the authenticator's credential ID — the lookup key for
    # usernameless sign-in (the assertion carries it; no address ever does).
    credential_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    # Last verified authenticator counter. Synced platform passkeys (iCloud
    # Keychain, Google Password Manager) legitimately report 0 forever — the
    # 0/0 case is normal, never treated as cloning (kickoff STEP 6).
    sign_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    # Comma-joined transport hints from enrolment ("internal,hybrid") —
    # informational only, never load-bearing for verification.
    transports: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    nickname: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    backup_eligible: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class WebauthnChallenge(Base):
    """One outstanding WebAuthn ceremony challenge (CK-10). Single-use and
    short-lived (5 minutes), exactly like every other token in this codebase —
    consumed on the first completion attempt, successful or not. Stored in the
    clear, unlike token hashes: a challenge is sent to the browser anyway; its
    security is the single use plus the signature binding, not secrecy.
    person_id is NULL for sign-in challenges — usernameless sign-in has no
    known person until the assertion resolves."""

    __tablename__ = "webauthn_challenges"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("people.id"), nullable=True, index=True
    )
    challenge: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    # "register" | "authenticate" — a challenge minted for one ceremony must
    # never complete the other.
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class TosAcceptance(Base):
    """Affirmative acceptance of the terms (roadmap §2): written at account
    creation, by a sign-in whose link carried a newer version than the
    person's newest, and by POST /me/terms-acceptance (CK-112). The text is
    routes/Tos.tsx and routes/Privacy.tsx (version 8 since CK-114, 7 at
    CK-112); each row records the
    version accepted, and the newest row is what the gate reads."""

    __tablename__ = "tos_acceptances"

    id: Mapped[UUID] = uuid_pk()
    person_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    accepted_ip: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    created_at: Mapped[datetime] = created_at_col()

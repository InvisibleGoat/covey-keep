from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_col, uuid_pk
from app.models.enums import (
    MEDIA_FAILURE_REASON,
    MEDIA_LAYER,
    MEDIA_STATUS,
    PUBLICATION_STATE,
    MediaFailureReason,
    MediaLayer,
    MediaStatus,
    PublicationState,
)


class Media(Base):
    """One logical photograph — and, since CK-32, the ingest job that
    produces it (media pipeline record §6.1: the media row IS the job; a
    `media_jobs` table beside `status` would be two places that can disagree
    about whether a photograph exists, the shape CK-13 banned for the
    refcount).

    Provenance (uploader, timestamp, gathering) is NOT NULL by design — the
    book cannot be built without it (roadmap §2). Media hangs off the
    GATHERING because the gathering is the keeping and storage unit (CK-12);
    the optional occurrence_id is a label, never an owner — which is why its
    FK carries ON DELETE SET NULL (0016): removing a date removes the label
    and keeps the photograph. Not a cascade, and not a third confirmable
    refusal beside CK-30's two.

    THIS ROW STORES NO OBJECT. The stored representations of the photograph
    are MediaDerivative rows (one per layer, below); the quarantine original
    that exists between `uploaded` and `ready` is addressed by a key DERIVED
    from this row's id (the intent endpoint and the worker compute the same
    key) and is never written to a column — a stored pointer to an object
    the publish step deletes would be a second representation of "is there
    still an original", beside `status`, waiting to disagree with it. The two
    `upload_*` columns are facts about the UPLOAD, fixed at intent and true
    at every rung: the declared MIME type (the allowlist's input) and the
    declared byte size (the presigned PUT signs it as Content-Length; the
    quota reservation sums it over an account's pending rows — record §6.6).
    Neither is the photograph's stored size or format — those are sums and
    values over the derivative rows, which is why the 0001 names
    `size_bytes`/`content_type` were retired rather than reinterpreted.

    Two gates, two columns, never collapsed (record §5): `status` is the
    machine's answer (the MediaStatus ladder) and `publication_state` is the
    host's — and since 0020 the host's gate is STAMPED when it opens
    (`published_at`, `published_by_person_id` — see the columns), as the
    takedown has been since 0001 (`removed_at`) — and since 0026 the
    takedown also records WHO (`removed_by_person_id`), which is what puts
    the photograph in the remover's bin and nobody else's (CK-63). `status` has NO server default — a writer must state the rung:
    a default of `processing` would let an omitted status be reclaimed by
    the worker fifteen minutes later against an object that was never
    uploaded.

    Job bookkeeping (record §6.2) rides here as columns: `attempts` (retry
    count), `available_at` (not claimable before — the backoff ladder),
    `claimed_at` (the reclaim clock), `last_error` (why the row is not
    progressing right now — see the column; names the outcome, never the
    file's contents) — and, since 0028 (CK-71), `failure_reason`: WHY a
    `failed` row failed, FOR THE PERSON, written beside `last_error` at the
    dead-letter and never derived from it (see the column)."""

    __tablename__ = "media"
    __table_args__ = (
        CheckConstraint(
            "uploader_person_id IS NOT NULL OR guest_name IS NOT NULL", name="identity_present"
        ),
    )

    id: Mapped[UUID] = uuid_pk()
    gathering_id: Mapped[UUID] = mapped_column(
        ForeignKey("gatherings.id"), nullable=False, index=True
    )
    # A label, never an owner: the photograph survives the removal of its
    # date and loses only the label (0016 — the CK-30 dormant 500, closed
    # for media by the phase that gives it a surface).
    occurrence_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("occurrences.id", ondelete="SET NULL"), nullable=True, index=True
    )
    uploader_person_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("people.id"), nullable=True
    )
    guest_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Decided at CK-34 (0017): NULL while the row waits in `pending_upload`,
    # stamped by the confirm step in the same transaction that moves status
    # to `uploaded`, never touched again — claimed_at's shape. The row is
    # born at intent, and that instant is already `created_at`; 0016's
    # now() default stamped intent time under this name, and an `intent_at`
    # rename would have been a second column carrying created_at's value.
    uploaded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Facts about the upload, fixed at intent (see the class docstring).
    upload_content_type: Mapped[str] = mapped_column(Text, nullable=False)
    upload_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # The machine's gate. No server default, deliberately.
    status: Mapped[MediaStatus] = mapped_column(MEDIA_STATUS, nullable=False)
    # Job bookkeeping (record §6.2). attempts counts from zero; available_at
    # is stamped by the confirm step (the claim predicate is
    # `available_at <= now()`, so a confirmed row must carry one — CK-34);
    # claimed_at and last_error are NULL until the worker first touches
    # the row.
    #
    # WHAT last_error MEANS (CK-57), and it is NARROWER THAN THE NAME: why
    # this row is not progressing RIGHT NOW — not the last thing that ever
    # went wrong with it. A row waiting on a backoff carries the retry
    # text, a dead row the dead-letter text, a row released because the
    # worker's credential was rejected says so (services/ingest.py
    # ERROR_CREDENTIAL_REJECTED — the release writes it, replacing a stale
    # one; until CK-57 it wrote nothing and a stale reason survived), and
    # a row with nothing wrong carries NULL (`ready`, `destroyed`, a fresh
    # mark). Every outcome overwrites or clears it; the one lag is while a
    # worker holds the row (claimed_at set), when it still shows the
    # reason it was waiting on before the claim. OPERATOR-ONLY: never in
    # an API body (api/media.py leaves it out of `_media_body` on purpose),
    # read by the worker's log lines and a person in psql; its content is
    # a stage name, an exception class and an S3 error code at most. The
    # verifier asserts the meaning on both ladders: every `failed` row
    # carries one, and every `destroying` row that has spent an attempt
    # and is not held carries one.
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    available_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    claimed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # WHY this row failed, FOR THE PERSON (0028, CK-71; pipeline record §6.5
    # as amended): one of four values that each name what the uploader can
    # do — `too_large` (the pixel guard; a smaller copy works), `unreadable`
    # (every other Undecodable; no copy of this file will),
    # `upload_incomplete` (the quarantine object was missing; upload again),
    # `interrupted` (the transient ladder spent, or three abandonments at
    # reclaim; upload again) — written by the worker at the dead-letter in
    # the SAME guarded statement as `status = 'failed'` and `last_error`
    # (services/ingest.py), and NEVER derived from `last_error` at runtime:
    # the one-time backfill in 0028 is the exception, by the stable prefix
    # of the text the code wrote, in the migration alone. SET IF AND ONLY
    # IF THE ROW IS `failed` (verifier-asserted): `failed` is terminal, so
    # nothing clears it, and a `ready` row never carries one. Where
    # `last_error` is the operator's and rides no body, this is the
    # person's and rides every media body — safe there, because none of
    # its four values names the file's contents. A `failed` row is visible
    # to its uploader alone (api/media.py::_visible_media) and admits one
    # act, dismiss, which DELETES the row — a failed row holds nothing but
    # the person's own filename and tags.
    failure_reason: Mapped[Optional[MediaFailureReason]] = mapped_column(
        MEDIA_FAILURE_REASON, nullable=True
    )
    # The host's gate — the ONE publication state the three layers share
    # (media-layers record §8). Revocation and removal act here, on the
    # logical photograph; the layers have no state of their own.
    publication_state: Mapped[PublicationState] = mapped_column(
        PUBLICATION_STATE, nullable=False
    )
    removed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # WHO removed this photograph (0026, CK-63; decisions/2026-09-27-two-
    # bins.md §3). There are two bins and a photograph is in exactly one —
    # the bin of whoever removed it — and this column is the ONLY thing
    # that decides which: equal to `uploader_person_id`, the uploader took
    # it back and it sits in their own bin (they alone see it, restore it,
    # destroy it); anyone else's id, the host (later a co-host) removed or
    # declined it and it sits in the gathering's bin, which the uploader
    # never sees again. Written by `remove` and `decline` in the SAME
    # guarded statement as `removed_at`, cleared with it by `restore`, and
    # left alone by `destroy` and the sweep — a destroyed row keeps its
    # remover as provenance, which is what the removal log (§5) reads.
    # NULL MEANS NO RECORDED REMOVER: every row removed before 0026 reads
    # NULL forever (nothing is backfilled — the 0018/0020 precedent), and
    # the read rule shows such a row to NOBODY rather than guess whether it
    # was a self-removal or a decline. Provenance, never a subject: no
    # delete rule, like `published_by_person_id`. Rides no response body.
    removed_by_person_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("people.id"), nullable=True
    )
    # The publication stamp (0020, CK-43; decisions/2026-09-13-the-hosts-
    # review.md §7): WHO published this photograph, and WHEN. `published_at`
    # is stamped in the same guarded statement that writes `live` — by the
    # worker where the gathering resolves open, by the host's publish where
    # it resolves gated — and only over `pending`, like the state itself.
    # `published_by_person_id` IS NULL WHEN THE RULE PUBLISHED IT: an
    # ungated gathering's rows are published by the ladder at `ready`, not
    # by a person, and NULL is that fact rather than missing data; non-NULL
    # means a host acted. Do not "fix" it to NOT NULL, and do not write the
    # host's id where the worker published. Nothing is backfilled: every row
    # published before 0020 reads NULL on both, forever (the 0018 filename
    # precedent). Provenance, never a subject — no delete rule, like
    # MediaTag.added_by_person_id (account deletion is anonymization). A
    # consent-evidence column, never telemetry: the person id rides no
    # response body.
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_by_person_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("people.id"), nullable=True
    )
    # Words on the photograph (0018, CK-39;
    # decisions/2026-09-10-captions-tags-and-finding-a-photograph.md).
    # `filename` is the uploader's original file name, taken at intent and
    # never changed — A DISPLAY STRING AND NOTHING ELSE: it never reaches a
    # storage key (quarantine_key / published_key are pure functions of the
    # row id), a path, or a header, and nothing relies on its extension (the
    # declared content type is advisory; the worker's decode decides).
    # Nullable with no backfill: every row written before 0018 reads NULL,
    # and NULL is the one representation of "no name" — a blank is refused
    # at the intent (the CK-13/CK-20 discipline). `caption` is the person's
    # own words over the file name, set by the uploader alone through
    # PATCH /media/{id} under merge-patch semantics (CK-22): explicit null
    # clears it, a blank is refused, absent leaves it alone. Tags are rows
    # (MediaTag, below), never an array column here.
    filename: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    caption: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # When the photo's BACKUP was written (0043, CK-114): a copy of the
    # print-size (archival) layer in the private backup bucket the worker
    # alone reaches, kept only to put photos back after a failure on
    # CoveyKeep's side. Set by the worker's `ready` statement itself (the copy
    # is written before it — services/ingest.py, PUBLISH step 3), or by the
    # backup pass for a photo ready before CK-114; cleared by the statement
    # that makes the row `destroyed`, whose routine deleted the copy first.
    # NULL on a `ready` row means "waiting for the pass" — the photos ready
    # before 0043 (nothing is backfilled), and a lost copy the restore script
    # re-opened. A time and nothing personal; it rides no body (api/media.py
    # leaves it out of `_media_body`) — an operator's fact, like `last_error`.
    backed_up_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = created_at_col()


class MediaTag(Base):
    """CK-39 — one free-text tag on one photograph: the UPLOADER'S OWN WORDS
    about their own photograph, and nothing more (0018;
    decisions/2026-09-10-captions-tags-and-finding-a-photograph.md).

    A table, not an array column on media: gathering-scoped tags and person
    tags are both plausible later, and a table makes each a smaller change
    (a decision already made before this phase; not re-opened here). One
    row per (photograph, tag) — `UNIQUE (media_id, tag)` — so a photograph
    cannot carry the same tag twice; the API also refuses two tags that
    differ only in case, treating them as one (case is preserved as typed,
    equality is case-insensitive — the search is too).

    THIS TABLE STORES NO GATHERING AND NO PERSON. No `gathering_id`: a tag
    hangs off a media row, which hangs off a gathering, and a column here
    would be a second representation of a fact the join already answers —
    the defect CK-13 banned for the refcount and CK-32 kept out of
    media_derivatives. And NO `person_id` for a tagged person, not even a
    nullable one: a free-text tag is a claim the uploader makes about their
    own photograph; a PERSON tag is a claim about someone else — the shape
    consent-and-compliance.md carries an open finding on (companion names,
    CK-29: personal data about a third party who never entered it and
    holds no account). When person tagging is decided it gets its own
    record and its own table, with the consent questions answered rather
    than inherited; a nullable `person_id` here would smuggle the feature
    in as a schema detail. `added_by_person_id` is provenance — who wrote
    the words — never a subject; it does not cascade from the person
    (account deletion is anonymization; the row stays attributed to the
    anonymized person, like every contribution).

    Rows are replaced wholesale on every tag write (the list IS the value —
    the companions shape) and deleted with their photograph
    (`ON DELETE CASCADE`): a tag on a deleted photograph is an assertion
    with nothing behind it, and a takedown removes the words with the
    picture, so no assertion outlives its subject."""

    __tablename__ = "media_tags"
    __table_args__ = (
        # One photograph, one tag, once. Leads with media_id, so it also
        # indexes the FK — no separate index (the 0014/0016 pattern).
        UniqueConstraint("media_id", "tag"),
    )

    id: Mapped[UUID] = uuid_pk()
    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media.id", ondelete="CASCADE"), nullable=False
    )
    tag: Mapped[str] = mapped_column(Text, nullable=False)
    # Provenance, never a subject (see the class docstring).
    added_by_person_id: Mapped[UUID] = mapped_column(
        ForeignKey("people.id"), nullable=False
    )
    created_at: Mapped[datetime] = created_at_col()


class MediaDerivative(Base):
    """One stored object: one layer (archival / web / thumbnail) of one
    photograph (CK-32; decisions/2026-09-07-media-derivative-schema-shape.md).
    The layers differ in storage class, in size, and in access pattern
    (`last_accessed` matters to the archival layer's tiering and never to
    the thumbnail's), which is what makes them rows rather than nine
    columns on media — and it is what lets the format change per layer
    (WebP today, AVIF later — media-layers §1/§5) without a migration, since
    `content_type` and `storage_key` record what was actually written.

    THE BINDING (media-layers record §8; consent record §1): this table has
    NO publication_state, NO removed_at, NO status, and no lifecycle column
    of its own — ever. Every piece of state lives on the media row, so "the
    three layers die as a unit" is enforced by there being no per-layer
    state to diverge, rather than remembered by every writer. The FK
    cascades for the same reason: a derivative row cannot outlive its
    photograph (the 0014 companions shape — containment, not a content
    cascade; nothing here cascades from a person). `verify_schema.py`
    asserts the absent columns so a later phase cannot quietly add one.

    Rows are written by the worker in the same transaction that moves the
    media row to `ready` — publish is the last step and is atomic (pipeline
    record §8) — so a derivative row never exists under a row that is not
    ready; the verifier asserts that too."""

    __tablename__ = "media_derivatives"
    __table_args__ = (
        # One row per layer per photograph. Leads with media_id, so it also
        # indexes the FK — no separate index (the 0014 companions pattern).
        UniqueConstraint("media_id", "layer"),
    )

    id: Mapped[UUID] = uuid_pk()
    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media.id", ondelete="CASCADE"), nullable=False
    )
    layer: Mapped[MediaLayer] = mapped_column(MEDIA_LAYER, nullable=False)
    # The published-bucket object key. One object, one row.
    storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # The layer's own MIME type — recorded, not derived from the layer,
    # because the web layer's format is expected to change.
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    # Bytes actually stored. The sum over a photograph's rows is what moves
    # gatherings.total_bytes at publish (record §6.6).
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Open text (database-schema decision 2 — R2 class names may change).
    # No server default: the worker states the class per layer; a default
    # of 'standard' would let an archival row silently land on the wrong
    # class.
    storage_class: Mapped[str] = mapped_column(Text, nullable=False)
    # Tiering input (~Phase 5); per object, which is the reason it moved
    # off the media row.
    last_accessed: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = created_at_col()

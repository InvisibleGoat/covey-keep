"""Who sees what, as SQL, in one place both services can ask (CK-119).

These rules stood in the routers until alerts: the worker decides who hears of
something at the moment it sends, and it must ask the very rules the API asks,
never a copy of them. It can't import a router, which would build the web
service's settings and engine (config.py), so the rules moved here with their
words, unchanged, and each router imports its own: api/media.py's
`_visible_media`, `_moderates` and `_in_gathering_bin`, api/gatherings.py's
`co_hosts_gathering` and `administers_gathering`, and api/groups.py's
`co_administers_group`, `administers_group` and `member_of`.

A `Reader` is anyone with a person: the caller's `AuthContext`, or someone the
worker is asking about.

Every EXISTS names what is its own (`correlate_except`): asked inside another
subquery, one that leaves it to SQLAlchemy ties the person to a table of its
own, and *does this person run the group* becomes *does anyone*.

The models and SQLAlchemy only; no logger.
"""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import and_, exists, or_, select

from app.models import (
    Gathering,
    GatheringCoHost,
    GatheringInvitation,
    GatheringMemberPlace,
    Group,
    GroupCoAdmin,
    Media,
    MediaStatus,
    MemberPlace,
    Membership,
    PublicationState,
)
from app.services.retention import REMOVED_BIN


class _Someone(Protocol):
    id: UUID
    account_id: UUID


class Reader(Protocol):
    person: _Someone


# The two rungs of the destruction ladder (CK-54, migration 0025). Named
# together because they are always asked about together: a row at either is
# visible to nobody (`visible_media`), counted by nobody (outside
# `keeping.IN_FLIGHT_STATUSES`, and not `ready`, so neither the quota nor
# the bin count sees it), and reachable by no act on this router.
DESTRUCTION_STATUSES = (MediaStatus.DESTROYING, MediaStatus.DESTROYED)


# --- who runs a place


def co_hosts_gathering(account_id: UUID, gathering_id):
    """The co-host half as ONE SQL criterion — TRUE when a co-host row
    names `account_id` on the gathering whose id is `gathering_id` (a
    column expression: `Gathering.id` in the list statement and, through
    `administers_gathering`, the joined `Gathering.id` in the media
    audience). An EXISTS over the relation's primary key: one index probe
    per candidate row."""
    return exists(
        select(GatheringCoHost.gathering_id)
        .where(
            GatheringCoHost.gathering_id == gathering_id,
            GatheringCoHost.account_id == account_id,
        )
        .correlate_except(GatheringCoHost)
    )


def administers_gathering(account_id: UUID):
    """`may_administer` as ONE SQL criterion against the JOINED `Gathering`
    (the caller's FROM has it — api/media.py joins it to `Media`): the
    host, or a co-host row. The host half reads the joined row's own
    column, so a NULL host matches nobody there exactly as `is_host` does;
    the co-host half is `co_hosts_gathering` correlated on `Gathering.id`.
    Pinned to agree with `may_administer` on every shape it can take."""
    return or_(
        Gathering.host_account_id == account_id,
        co_hosts_gathering(account_id, Gathering.id),
    )


def co_administers_group(person_id: UUID, group_id):
    """The co-admin half as ONE SQL criterion — TRUE when a co-admin row
    names `person_id` on the group whose id is `group_id` (a column
    expression: `Group.id` in the list statement). An EXISTS over the
    relation's primary key: one index probe per candidate row."""
    return exists(
        select(GroupCoAdmin.group_id)
        .where(GroupCoAdmin.group_id == group_id, GroupCoAdmin.person_id == person_id)
        .correlate_except(GroupCoAdmin)
    )


def administers_group(person_id: UUID):
    """`may_administer_group` as ONE SQL criterion against `Group` in the
    caller's FROM: the admin column, or a co-admin row. A NULL admin
    matches nobody there exactly as `is_group_admin` does."""
    return or_(Group.admin_person_id == person_id, co_administers_group(person_id, Group.id))


def member_of(person_id: UUID, group_id):
    """A membership row for `person_id` on the group whose id is `group_id`
    — the read audience's membership half, as an EXISTS."""
    return exists(
        select(Membership.id)
        .where(Membership.group_id == group_id, Membership.person_id == person_id)
        .correlate_except(Membership)
    )


# --- who sees a photograph


def moderates(account_id: UUID):
    """WHO MAY READ THE GATHERING'S BIN, RESTORE FROM IT, AND SEND SOMEONE
    ELSE'S PUBLISHED PHOTOGRAPH TO IT, as one SQL criterion against the
    joined `Gathering` (CK-66; two-bins record §1.3): THE HOST OR A
    CO-HOST — `api/gatherings.py::administers_gathering`, the SQL
    `may_administer`, since CK-68. Until then this read the host column
    alone and promised that co-hosts would widen HERE and nowhere else;
    they did. This expression gates the bin's read (`visible_media`'s
    gathering-bin branch, and so `/url` and the `removed=true` view), the
    restore (`_restorable_row`) and the takedown (`_may_send_to_bin`).
    EMPTYING never reads it: `destroy` stays behind `_may_destroy` (the
    host, or the uploader for their own — co-hosts §4 as amended by
    two-bins: a co-host may bin and restore, never empty or delete
    permanently), so this criterion gates nothing irreversible. A NULL
    `host_account_id` (the claimable state) matches nobody on the host
    half; a co-host row on a hostless gathering still matches (co-hosts
    §7, provisionally)."""
    return administers_gathering(account_id)


def in_gathering_bin():
    """A row that is IN THE GATHERING'S BIN, by shape alone (two-bins
    record §1.3; CK-66): `removed`, with a RECORDED remover who is someone
    other than the uploader — a moderation removal or a decline. A
    self-removal has remover = uploader (the personal bin); a NULL remover
    is NO recorded remover, nobody's bin. `IS DISTINCT FROM`, never `!=`:
    a guest upload has a NULL `uploader_person_id`, and `removed_by !=
    NULL` is NULL, which would silently drop the guest's removed
    photograph out of the host's bin. WHO may look at such a row is
    `moderates`' question, asked beside this in `visible_media`; this
    expression only says WHICH bin the row is in, so `list_media` can
    show the bin view (visibility AND this) and keep the default list
    clean (visibility AND NOT this) without a second spelling of the
    criterion."""
    return and_(
        Media.publication_state == PublicationState.REMOVED,
        Media.removed_by_person_id.is_not(None),
        Media.removed_by_person_id.is_distinct_from(Media.uploader_person_id),
    )


def visible_media(reader: Reader, now: datetime):
    """WHO MAY SEE THIS PHOTOGRAPH — the decision record's rule as ONE SQL
    criterion over `Media` joined to its `Gathering` (the join is the
    caller's; `Gathering.host_account_id` is read here). Used by both read
    endpoints, so the list and the per-object read can never disagree, and
    evaluated in the database rather than in the response layer, so a row
    the caller may not see is never even fetched.

    Three cases, and only `live` is the gathering's read audience:
      - `live`    → host, accepted invitee, or SHARED WITH (CK-77: a
                    `shared_with` row in `gathering_member_places` — the
                    memory tier, the participation record §4; as EXISTS
                    subqueries, list_gatherings' shape). NEVER THE KEEPER
                    (CK-77 — keeping lets no one in; from CK-49b to CK-77
                    `keeping.keeps_gathering` stood here) and never a
                    `left_out` row, which no read path opts into.
      - `pending` → the UPLOADER or the HOST, and nobody else. A keeper is
                    not an approver; an invitation is visibility of the
                    gathering, not of unreviewed media. A `failed` row is
                    `pending` too and is the UPLOADER's ALONE — the second
                    `status` term, (2) below (CK-71).
      - `removed` → the bin of whoever removed it, within REMOVED_BIN of
                    `removed_at` (CK-63; the gathering's bin readable
                    since CK-66 — two-bins record §1–§3). Two branches:
                    (a) THE UPLOADER, when the remover is the caller —
                    their own bin; (b) THE HOST OR A CO-HOST
                    (`moderates` — the SQL `may_administer` since CK-68,
                    the one place they widened), when the remover is
                    RECORDED and is someone OTHER than the uploader —
                    the gathering's bin (`in_gathering_bin`, which
                    spells why it is `IS DISTINCT FROM` and never `!=`).
                    The consequences, each intended: the uploader of a
                    host-removed photograph still sees NOTHING — (b) is
                    the host's alone, and §2 of the record forbids the
                    uploader a way back to a moderation removal; a row
                    with a NULL remover (removed before 0026) is visible
                    to NOBODY, the host included — conservative on
                    purpose, because a self-removal and a decline cannot
                    be told apart after the fact and showing a declined
                    photograph to its uploader is the harm the record
                    exists to prevent; a host who removes THEIR OWN
                    photograph is its uploader and its remover, so it
                    stays in their own bin and never appears in the
                    gathering's; an uploader still cannot reach a
                    photograph the host removed (`_removable_row` and
                    `_restorable_row` read through this criterion), while
                    the host can now OPEN a gathering-bin photograph (to
                    decide), RESTORE it, and DESTROY it — emptying, one
                    photograph at a time. A removed row with no
                    `removed_at` is malformed and is visible to nobody
                    (the strict direction).

    TWO THINGS HERE CONSULT `status`, AND ONLY TWO — each because the
    publication-state branches above cannot carry it.

    (1) A ROW IN DESTRUCTION IS VISIBLE TO NOBODY (CK-54), whatever its
    publication state. The
    bin record §7.2 kept a destroyed photograph's `media` row — and until
    CK-108 its filename, its caption and its tags, which the mark now
    clears (database-schema decision 56). The row is still kept, with its
    provenance, and it must be UNREACHABLE BY ANY LIST, SEARCH OR SURFACE;
    that record says it "follows from the row leaving `ready`". It does
    not follow on its own — every branch above turns on
    `publication_state`, so a destroyed `live` row would go on being
    listed. So the exclusion is written here, in the one criterion both
    read endpoints (and the words patch, and the review acts) apply, rather
    than left to each of them to remember. It is also what makes a destroy
    IMMEDIATE from the caller's side: the moment the marking statement
    commits, the photograph is gone from every surface, before a single
    byte has been deleted.

    (2) A `failed` ROW IS VISIBLE TO ITS UPLOADER ALONE (CK-71; pipeline
    record §6.5: "failure belongs to the uploader"). A dead-lettered row
    stays `pending` — no dead-letter path touches `publication_state` — so
    without this term the `pending` branch would show it to the host, who
    can do nothing with it: there is no photograph to review, nothing to
    publish or decline, and the only act a failed row admits (dismiss, the
    end of this module) is the uploader's. Until CK-71 the host read every
    guest's failure beside a "Try again" that opened the host's own picker
    — an artifact of a failed row staying `pending`, never a decision. A
    host's OWN failed row is still theirs, because they are its uploader.
    A guest upload's failed row (no uploader person) is visible to nobody;
    the guest flow is unbuilt, and that is recorded rather than decided.

    Nothing else consults `status`: a `pending_upload` row is as visible to
    its uploader as a `ready` one — the list shows the rung; the URL
    endpoint refuses to mint for anything but `ready` separately."""
    account_id = reader.person.account_id
    person_id = reader.person.id
    # The host column alone — NOT `moderates`: `live` admits the read
    # audience (a co-host is in it by construction, as an accepted
    # invitee), and `pending` is RESERVED (below).
    hosts = Gathering.host_account_id == account_id
    is_uploader = Media.uploader_person_id == person_id
    invited = exists(
        select(GatheringInvitation.id)
        .where(
            GatheringInvitation.person_id == person_id,
            GatheringInvitation.gathering_id == Media.gathering_id,
        )
        .correlate_except(GatheringInvitation)
    )
    # The memory tier's own term (CK-77): a `shared_with` place row — the
    # photographs reach the shared-with, nothing else does. `left_out` is
    # deliberately not a term anywhere.
    shared_with = exists(
        select(GatheringMemberPlace.gathering_id)
        .where(
            GatheringMemberPlace.person_id == person_id,
            GatheringMemberPlace.gathering_id == Media.gathering_id,
            GatheringMemberPlace.place == MemberPlace.SHARED_WITH,
        )
        .correlate_except(GatheringMemberPlace)
    )
    return and_(
        Media.status.notin_(DESTRUCTION_STATUSES),
        # (2) in the docstring (CK-71): a failed row is the uploader's
        # alone. `is_uploader` is NULL for a guest upload (no uploader
        # person), so such a failed row is visible to nobody.
        or_(Media.status != MediaStatus.FAILED, is_uploader),
        or_(
            and_(
                Media.publication_state == PublicationState.LIVE,
                or_(hosts, invited, shared_with),
            ),
            # RESERVED (CK-68; co-hosts §4; who-may-see §2): the uploader
            # and THE HOST. Never `moderates` here — a co-host is not an
            # approver, and seeing what the host has not decided on is the
            # approver's half of the consent gate. Do not widen. (A `failed`
            # row is `pending` too; the status term above keeps it from the
            # host — CK-71.)
            and_(Media.publication_state == PublicationState.PENDING, or_(is_uploader, hosts)),
            and_(
                Media.publication_state == PublicationState.REMOVED,
                Media.removed_at.is_not(None),
                Media.removed_at > now - REMOVED_BIN,
                or_(
                    # (a) Your bin (CK-63): your own upload, removed by
                    # YOU. A NULL remover fails this on purpose.
                    and_(is_uploader, Media.removed_by_person_id == person_id),
                    # (b) The gathering's bin (CK-66): the host — or a
                    # co-host, since CK-68 — where someone other than the
                    # uploader removed it — a moderation removal or a
                    # decline. `in_gathering_bin`
                    # carries the IS DISTINCT FROM (a guest upload has a
                    # NULL uploader) and the IS NOT NULL (a pre-0026 row
                    # is in nobody's bin).
                    and_(moderates(account_id), in_gathering_bin()),
                ),
            ),
        ),
    )

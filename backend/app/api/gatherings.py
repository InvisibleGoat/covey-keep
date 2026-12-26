"""Gathering and occurrence CRUD (CK-16) — the keeper schema's first surface.

The load-bearing rule is the creation transaction: a gathering, its
occurrences, and the creator written as its keeper are born TOGETHER
(keeper record §9.2 — creator is first keeper and host). A gathering must
never exist with zero keepers, not even transiently within the request, so
creation routes through services/keeping.py::keep and commits once.

A GATHERING IN A GROUP (CK-76 — the belongs-to link,
decisions/2026-09-02-groups-as-homes.md §3; decisions/2026-10-23-joining-a-
group-and-co-admins.md §4; decisions/2026-10-04-a-groups-gathering-stays-in-
the-group.md §4, §9): `POST /gatherings` with a `group_id` — the caller a
MEMBER of that group (the person spine, `member_of`; anyone else draws the
group's 404 byte-identical to a missing group) and the group a HOUSEHOLD
(any other type a field-level 422 at `group_id`, the rung-2 gate's shape) —
writes `owning_group_id`, NO keeper of the gathering's own (the CHECK
forbids both, and `keep()` does not run: the group's keeper answers,
through services/keeping.py's resolver, from the first row), the caller as
creator and host, its occurrences, AND one person-targeted
`gathering_invitations` row for every other member whose person is not
anonymized, `invited_by_person_id` the creator — all in the one
transaction (services/groups.py::invite_group_members). EVERY MEMBER'S
PLACE IS A ROW, never computed from membership at read time (the archive
record §6.1: removing someone from the group must never silently revoke
their gatherings); a newcomer's rows for the group's UPCOMING gatherings
are written when they join (services/groups.py, called by the two
admission paths). A group gathering never
moves between groups and never gains a group after creation (the archive
record §9; `GatheringPatch` forbids the field). It is MEMBERS ONLY while
its outside invitations are off (CK-92), the default: api/invitations.py
then refuses an emailed invitation to it with a 409 `members_only`. Every gathering body carries
`group` — `{"id", "name"}` or null — and, since CK-83a, `cover` —
`{"source": "photo", "media_id", "set_at"}` or null, the memory view
included (set and cleared by api/covers.py; cleared too when the photograph
stops being published).

THE HOST'S CHOICE — THREE PLACES (CK-77, Groups 2b; the 2026-10-04 record
§4, §9, §10; the participation record §4). Each member of the group holds
ONE of three places on a group's gathering, every one a row and never a
lookup: INVITED — logistics and memory, today's `gathering_invitations` row,
unchanged in meaning; SHARED WITH — memory only, the photographs and never
the time, the place, the RSVP, the invitation list or an upload, a
`gathering_member_places` row (`shared_with`); LEFT OUT — no trace, absent
from every list, count and group listing until the host changes their
place, a `gathering_member_places` row (`left_out`). THE TWO NEW PLACES ARE
A SIBLING RELATION, NEVER A KIND ON `gathering_invitations`: every existing
check that admits an invitee stays correct by construction, and a place row
grants nothing until a read path opts in to it — `shared_with` is opted into
by exactly `_gathering_for_memory` below and api/media.py::_visible_media's
`live` branch; `left_out` by nothing. The host chooses at create (`POST
/gatherings` with `group_id` takes `invited` and `left_out`, lists of
MEMBERSHIP ids — CK-75's member handle; everyone else is shared with) or
later (`GET`/`PUT /gatherings/{id}/places`, delegable — the host or a
co-host), and whether they chose is a fact on the gathering,
`invitees_chosen` — once chosen, chosen — which decides a newcomer's place
(services/groups.py). A co-host, and a member who has answered a date,
cannot be moved away from invited; the host's own membership has no place.

KEEPING LETS NO ONE IN (CK-77; keeping-explained §5.11, Steven 2026-10-24).
Who sees a gathering is its host, its co-hosts and the people it invites or
shares with — never its keeper by keeping, and never the keeper of the group
it belongs to: in a family group the keeper is often the very person a
surprise is for, and a group can be kept by someone outside it (CK-75). From
CK-49b to CK-77 every read loader and both list criteria admitted the
resolved keeper; since CK-77 no audience criterion names a keeper column or
services/keeping.py's resolver, and this module imports neither
`keeps_gathering` nor `resolved_keeper_of` (pinned). The keeper is still
charged for every photograph (api/media.py::_enforce_limits — the quota
path, untouched).

Authorization, applied uniformly: mutations require the caller to ORGANISE
the gathering — the host (`host_account_id`, the admin column renamed at
CK-28 ahead of co-hosts) OR, since CK-68, a co-host: a row in
`gathering_co_hosts` BESIDE that column, never a second value in it
(decisions/2026-09-03-co-hosts.md §1–§2; the two helpers below — `is_host`
for the reserved set, `may_administer` for the delegable one — and the
audit that classified every check in the backend as one or the other,
§5). The one exception on this router is the review switch,
`requires_approval_override`, which stays the host's: a co-host sending it
draws a field-level 422, never a silent drop. READS HAVE TWO TIERS, two
loaders named for the set they admit (the CK-68 idiom; CK-77): THE INVITED
TIER — `_gathering_for_invited`: the host, a co-host, or a person holding a
person-targeted `gathering_invitations` row — is logistics and memory, and
is what the upload intent, RSVP (api/rsvps.py) and the publish batch take;
THE MEMORY TIER — `_gathering_for_memory`: the invited tier OR a person
holding a `shared_with` place row, answering which VIEW the caller gets,
`full` or `memory` — is what the detail and the media list take. A
`left_out` row admits nothing. Every body carries `caller_view`, and in the
memory view `occurrences`, `rsvp_list_visibility`, `next_occurrence` and
`occurrence_count` are NULL — withheld, never `[]` or 0, which would claim a
gathering with no dates (the CK-30 precedent) — and so, on the detail body,
is `invited_count` (CK-103). The checks are written
against the host/co-host/invitation/place facts, never "is creator" and
never the keeper. Non-permitted access is a 404, never a 403: the existence
of a gathering is not public information. THE LIST IS THE MEMORY TIER'S
AUDIENCE — invited OR host OR co-host OR shared with, still ONE statement
(CK-76 widened it to the host and co-hosts, closing the gap CK-68 recorded;
CK-77 put the shared-with in and took the keeper out), the invited fact a
column so each item knows its view. `GET /groups/{id}/gatherings` is the
same statement over one group's gatherings, for the group's members.

The publication gate (CK-41; decisions/2026-09-09-consent-gate-defaults.md
2.0.0): `requires_approval` is RESOLVED, never set. Creation writes nothing
to the column — it is NULL, "nobody has decided" — and the answer comes
from the ladder in services/publication.py at the moment it is needed (the
worker's publish transaction; every gathering body here): the host's own
setting, else the home group's default, else the type's template, else the
join shape, with an ORGANIZATION host gated as a backstop beneath the two
rungs a person sets. CK-16's hard-coded `requires_approval=True` was a
fail-closed interim (database-schema decision 22) that stood for two weeks
looking like a design; it is gone, and so is the discipline that set the
column explicitly on every create — inverted on purpose (decision 33):
that discipline existed so a server default could never become the
product rule, and with the default dropped and NULL meaning inherit,
writing ANYTHING at create would be the new way to defeat the rule. Do not
"fix" the create path back to setting it. In every gathering body
`requires_approval` is the EFFECTIVE value (a plain boolean, so no
consumer handles a null) and `requires_approval_override` is the host's
own setting (null = inherited) — readable since CK-41 and, since CK-44,
WRITABLE through PATCH: `true` gates, `false` opens, an explicit `null`
clears to inherit, absent leaves it alone (the CK-22 clearing rule
exactly). The effective value stays read-only — one writable
representation of the gate, never two. The override ships after CK-43's
review surface (the host's queue, publish and decline — api/media.py) on
purpose: an override that could turn review ON before anything could
approve a photograph would have created a gathering whose photographs
could never be published. A gathering whose review is turned OFF with a
photograph still waiting publishes nothing as a side effect — the
frontend keeps the host's queue rendered while anything waits
(decisions/2026-09-13-the-hosts-review.md §13); nothing here moves a
media row on the way off, and nothing ever may.
`requires_approval` governs contributions WITHIN the gathering; the
gathering itself is created `live` (its own visibility is
publication_state, a separate fact — never conflate the two).

Patch semantics (CK-22 — JSON Merge Patch): a field ABSENT from a PATCH body
leaves the stored value alone; an explicit `null` clears it, where the column
allows. The clearable set is exactly ends_at, location, and map_url. starts_at
and title are NOT NULL — an explicit null is a field-level 422 — and
memorial_decedent_name is gated by the memorial CHECK (present iff the type is
memorial), so clearing it on a memorial would violate the constraint and it is
already NULL everywhere else: refused, never an IntegrityError-turned-500.
Pydantic hands both absent and explicit-null to the model as None, so the
distinction lives in `model_fields_set` — the set of fields actually present
in the request body. Blank is NOT a clear: `""` keeps its field-level 422
(decisions/2026-08-27-optional-field-clearing.md).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal, Mapping, Optional
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)
from sqlalchemy import and_, case, delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_auth_context, get_auth_context_before_terms, get_db
from app.api.groups import (
    _group_for_read,
    _no_such_member,
    _not_found as _group_not_found,
    may_administer_group,
    member_of,
)
from app.models import (
    Account,
    AccountKind,
    CapabilityProfile,
    Gathering,
    GatheringCoHost,
    GatheringInvitation,
    GatheringInvitationPending,
    GatheringMemberPlace,
    GatheringOutsideAlertDismissal,
    GatheringType,
    Group,
    GroupType,
    MemberPlace,
    Membership,
    Occurrence,
    Person,
    PublicationState,
    RSVP,
    RSVPListVisibility,
)
from app.services import publication
from app.services.chat_reading import end_chat_access
from app.services.chat_timeline import hidden_now, note_shown_again
from app.services.group_chat import setting_line
from app.text import AwareInstant, Text
from app.services.groups import invite_group_members, place_group_members
# `keep` alone: no keeper read here since CK-77 — keeping lets no one in, and
# neither `keeps_gathering` nor `resolved_keeper_of` may be imported by a
# router that decides an audience (pinned).
from app.services.keeping import keep

router = APIRouter(prefix="", tags=["gatherings"])

MAX_TITLE_LENGTH = 200
MAX_DECEDENT_NAME_LENGTH = 200
MAX_LOCATION_LENGTH = 200
# URLs run longer than names — a full Google Maps link with a data= segment
# clears 200 easily — so the cap is the conventional URL bound, not the title's.
MAX_MAP_URL_LENGTH = 2000

# A season's occurrences must fall within one year of the earliest starts_at
# (keeper record §9.2: beyond that is a new season). App-layer by design — the
# schema deliberately treats no gathering type specially, and must not start.
SEASON_MAX_SPAN = timedelta(days=365)

# The stable marker on the confirmable refusal (CK-30): DELETE /occurrences
# refuses a date that has RSVPs with a 409 carrying this code and the count,
# and proceeds when the request repeats with ?confirm=true. The frontend
# switches on this marker, never on the message's wording — the OTHER refusal
# on that endpoint (the last-occurrence rule, a 422) is not confirmable, and
# the two must stay machine-distinguishable.
CONFIRMATION_REQUIRED = "confirmation_required"

# The caller-relative role on every gathering body (CK-68): what THE CALLER
# is to this gathering — `host`, `co_host`, or null — so the frontend renders
# the widened controls without re-deriving the rule from account ids it
# mostly cannot see. Never the co-host LIST on the body: that is
# api/co_hosts.py's, readable by the host and the co-hosts alone.
ROLE_HOST = "host"
ROLE_CO_HOST = "co_host"

# The caller-relative VIEW on every gathering body (CK-77): `full` for the
# invited tier — the host, a co-host, an invitee — and `memory` for a member
# only shared with the gathering, who gets the photographs and none of the
# logistics (the participation record §4). In the memory view the four
# logistics fields are NULL — withheld, never empty.
VIEW_FULL = "full"
VIEW_MEMORY = "memory"

# The three places a group member can hold on a group's gathering (CK-77).
# `invited` is a `gathering_invitations` row and not a label on the places
# table (models/enums.py::MemberPlace says why); the other two are.
PLACE_INVITED = "invited"
PlaceChoice = Literal["invited", "shared_with", "left_out"]

# The stable codes on the places surface (the CK-30 marker precedent): the
# frontend switches on these, never on wording. On the create's two lists
# and the PUT, as the entry's or the field's `code`:
NOT_A_MEMBER = "not_a_member"  # not a live member of this gathering's group
IS_HOST = "is_host"  # the host's own membership — the host has no place
DUPLICATE = "duplicate"  # an id twice, or in both lists
# On the PUT, as a 409's `code`:
IS_CO_HOST = "is_co_host"  # a co-host stays invited; remove them as one first
HAS_ANSWERED = "has_answered"  # a member who answered a date stays invited
NOT_IN_A_GROUP = "not_in_a_group"  # a standalone gathering has no places

# One message for a gathering created in a group of a refused type — the
# groups router's own gate (api/groups.py::GROUP_TYPE_GATE_MESSAGE) in the
# gathering's words: it names the gate rather than the type, so a reader
# learns what would have to exist first. Unreachable today — every group is
# a HOUSEHOLD, because the group create refuses the other three — and kept
# so the rule is written where the rows are, not remembered.
GROUP_GATHERING_TYPE_GATE_MESSAGE = (
    "a gathering can belong to a HOUSEHOLD group only — TEAM, CONGREGATION and "
    "CLUB groups wait for the home group's publication default (rung 2 of the "
    "publication ladder)"
)


def _not_found() -> HTTPException:
    # One body for "does not exist" and "exists but you may not see it",
    # indistinguishably — the existence of a gathering is not public
    # information (same posture as the passkey DELETE's 404).
    return HTTPException(404, "No such gathering.")


def _field_422(
    field: str, message: str, *, where: str = "body", error_type: str = "value_error"
) -> HTTPException:
    # App-layer validation that needs DB state (the row's type, its other
    # occurrences) can't live in the Pydantic model — but its failures wear
    # the same field-level shape FastAPI's validation errors do, so the
    # frontend renders inline errors from one code path. `error_type` is the
    # entry's `type`: Pydantic's `value_error` unless the refusal carries a
    # STABLE CODE of its own for the frontend to switch on — never the
    # wording (the CK-30 marker precedent). The one such code today is the
    # upload gate's `keeper_space_full` (api/media.py, CK-74); the message is
    # the same whatever the type says.
    return HTTPException(
        422, detail=[{"loc": [where, field], "msg": message, "type": error_type}]
    )


def _clean_title(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("title cannot be empty")
    if len(value) > MAX_TITLE_LENGTH:
        raise ValueError(f"title is limited to {MAX_TITLE_LENGTH} characters")
    return value


def _clean_decedent_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("the decedent's name cannot be empty")
    if len(value) > MAX_DECEDENT_NAME_LENGTH:
        raise ValueError(
            f"the decedent's name is limited to {MAX_DECEDENT_NAME_LENGTH} characters"
        )
    return value


def _clean_location(value: str) -> str:
    # NULL is the ONE representation of "no location" (the CK-13 discipline —
    # no second representation that can disagree). A blank is not a value and
    # not a clear: clearing is an explicit null on a PATCH (CK-22), and this
    # refusal is what keeps "" from becoming a second spelling of "absent"
    # through the front door.
    value = value.strip()
    if not value:
        raise ValueError("location cannot be empty — leave it out instead")
    if len(value) > MAX_LOCATION_LENGTH:
        raise ValueError(f"location is limited to {MAX_LOCATION_LENGTH} characters")
    return value


# One message for every scheme failure, and it never echoes the rejected
# value — a rejection message that reflects its input is itself a small
# injection surface (and a map link can identify a home, so it is never
# logged either).
MAP_URL_SCHEME_MESSAGE = "a map link must start with http:// or https://"


def _clean_map_url(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("map link cannot be empty — leave it out instead")
    if len(value) > MAX_MAP_URL_LENGTH:
        raise ValueError(f"map link is limited to {MAX_MAP_URL_LENGTH} characters")
    # Scheme allowlist (CK-21): the value is rendered as a link href, so any
    # non-http(s) scheme — javascript:, data:, vbscript: — is script execution
    # in a reader's browser: XSS with no HTML injection anywhere. The scheme
    # is PARSED, never prefix-matched: urlsplit strips embedded tab/CR/LF the
    # same way browsers do ("java\tscript:" parses as javascript), and the
    # explicit control-character rejection closes the gap on runtimes whose
    # parser disagrees. Requiring a netloc keeps the accepted set to what the
    # message promises — a literal http:// or https:// prefix.
    if any(c in value for c in "\t\r\n"):
        raise ValueError(MAP_URL_SCHEME_MESSAGE)
    parts = urlsplit(value)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError(MAP_URL_SCHEME_MESSAGE)
    return value


def _season_span_error(span: timedelta) -> str:
    return (
        "a season's occurrences must all fall within one year of its earliest "
        f"date — this would make the span {span.days} days"
    )


class OccurrenceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # AwareDatetime: a timestamp without a zone is a field-level 422, never an
    # asyncpg encoding error surfacing as a 500 (the columns are timestamptz).
    starts_at: AwareInstant
    ends_at: Optional[AwareInstant] = None
    location: Optional[Text] = None
    map_url: Optional[Text] = None

    @field_validator("location")
    @classmethod
    def _location(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else _clean_location(value)

    @field_validator("map_url")
    @classmethod
    def _map_url(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else _clean_map_url(value)


class GatheringCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Field order matters: gathering_type validates first, so the two
    # validators below can read it from info.data for their cross-field checks
    # and still report against their OWN field (a field-level 422, not a
    # body-level one).
    gathering_type: GatheringType
    title: Text
    # validate_default=True: the validator must run when the field is ABSENT
    # too — a memorial with no name at all is the case the CHECK constraint
    # would otherwise catch as an IntegrityError-turned-500.
    memorial_decedent_name: Optional[Text] = Field(default=None, validate_default=True)
    occurrences: list[OccurrenceIn] = Field(min_length=1)
    # The belongs-to link (CK-76): the group this gathering is created IN,
    # or absent for a standalone gathering — creation then is exactly what
    # it was. The membership and the HOUSEHOLD checks need the database and
    # live in the endpoint; this field is only the id. Set ONCE, here: a
    # gathering never gains a group later and never moves between groups
    # (`GatheringPatch` forbids the field — the archive record §9).
    group_id: Optional[UUID] = None
    # The host's choice at create (CK-77; the 2026-10-04 record §4), each a
    # list of MEMBERSHIP ids — the handle every member reads in `GET
    # /groups/{id}/members` (CK-75), never a person id or an account id.
    # `invited`: when present, EXACTLY these members are invited. `left_out`:
    # these members are left out. Every other live member is shared with.
    # `left_out` without `invited`: every member not left out is invited.
    # Either list present sets `invitees_chosen` true; neither is CK-76's
    # whole-group create, byte for byte. Either list without `group_id` is a
    # 422 at the list. The membership checks need the database and live in
    # the endpoint (item-level 422s with stable codes); these fields are only
    # the ids.
    invited: Optional[list[UUID]] = None
    left_out: Optional[list[UUID]] = None

    @field_validator("gathering_type")
    @classmethod
    def _not_a_container(cls, value: GatheringType) -> GatheringType:
        # Two types no person creates, each refused here, a field-level 422
        # before anything is written; the other validators read the type from
        # info.data, find none and report nothing more. A group's chat
        # container (CK-102; the chat record P5) is made by
        # services/group_chat.py alone. A memorial is SHELVED (CK-108;
        # Steven's decision of 2026-12-03): nobody can make one, with a name
        # or without, alone or in a group. A memorial made
        # before keeps its page, its label, its chat and its edit path, and
        # the code that serves it (`_decedent_iff_memorial` below, the
        # exemptions, the CHECK, the label) stays, reached by no create.
        if value == GatheringType.GROUP_MEDIA:
            raise ValueError("a group's chat is made with the group, never created as a gathering")
        if value == GatheringType.MEMORIAL:
            raise ValueError("A memorial can't be created.")
        return value

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _clean_title(value)

    @field_validator("memorial_decedent_name")
    @classmethod
    def _decedent_iff_memorial(cls, value: Optional[str], info) -> Optional[str]:
        # The Pydantic half of the memorial gate (keeper record §9.4): a named
        # decedent when and only when the type is memorial. The DB CHECK stays
        # as the backstop; this is the UX — a field error, never a 500.
        gathering_type = info.data.get("gathering_type")
        if gathering_type is None:
            return value  # gathering_type itself failed; report only that
        if gathering_type == GatheringType.MEMORIAL:
            if value is None:
                raise ValueError("a memorial requires the decedent's name")
            return _clean_decedent_name(value)
        if value is not None:
            raise ValueError("only a memorial carries a decedent's name")
        return None

    @field_validator("occurrences")
    @classmethod
    def _season_span(cls, value: list[OccurrenceIn], info) -> list[OccurrenceIn]:
        if info.data.get("gathering_type") == GatheringType.SEASON and len(value) > 1:
            starts = [o.starts_at for o in value]
            span = max(starts) - min(starts)
            if span > SEASON_MAX_SPAN:
                raise ValueError(_season_span_error(span))
        return value


class GatheringPatch(BaseModel):
    # The patchable surface is title + memorial_decedent_name +
    # rsvp_list_visibility + requires_approval_override ONLY, mirroring
    # /me/profile: unknown fields are a 422, never a silent no-op.
    # Everything else on the row is either immutable history
    # (created_by_account_id), lifecycle owned by services/keeping.py, or a
    # later phase's surface. `requires_approval` — the EFFECTIVE value the
    # body carries — is deliberately NOT here: it is resolved, never
    # written, and a second writable representation of the gate is the
    # defect class database-schema decision 20 exists to prevent. Nor is
    # `group_id` (CK-76): a gathering never moves between groups and never
    # gains one after creation — the archive record §9, a consent reason
    # (a move would change the default it inherits at rung 2) — so the
    # field draws the unknown-field 422 here, pinned.
    #
    # `requires_approval_override` (CK-44; consent-gate-defaults §10.3, §5)
    # is rung 1 of the publication ladder — the host's own choice, the one
    # rung a person sets on the gathering — writable at last, and it shipped
    # AFTER CK-43's review surface on purpose: an override that could turn
    # review ON before anything could approve a photograph would have
    # created a gathering whose photographs could never be published.
    model_config = ConfigDict(extra="forbid")

    title: Optional[Text] = None
    memorial_decedent_name: Optional[Text] = None
    rsvp_list_visibility: Optional[RSVPListVisibility] = None
    # Tri-state, and every value is a real request: True gates, False opens
    # ("open regardless of what my group later says" — accepted, and
    # produced by nothing until rung 2 gives it a meaning), and an EXPLICIT
    # null clears to inherit (NULL in the column — the ladder answers again).
    # No validator: null is the clear, the one field on this model that
    # follows the CK-22 rule in full. Absent, as everywhere, leaves it alone.
    requires_approval_override: Optional[bool] = None

    # Field validators run only when the field is PRESENT in the body
    # (validate_default is off), so a None inside one is an explicit null —
    # the merge-patch "clear" request (CK-22) — and none of the THREE text /
    # enum fields is clearable: title is NOT NULL, the memorial CHECK
    # requires the decedent's name present iff the type is memorial (so
    # clearing it on a memorial would violate the constraint, and it is
    # already NULL on everything else), and rsvp_list_visibility is NOT
    # NULL — the list always has SOME visibility. Every refusal is a
    # field-level 422, never a constraint firing as a 500.

    @field_validator("title")
    @classmethod
    def _title(cls, value: Optional[str]) -> str:
        if value is None:
            raise ValueError("title cannot be cleared — provide a new title")
        return _clean_title(value)

    @field_validator("memorial_decedent_name")
    @classmethod
    def _decedent(cls, value: Optional[str]) -> str:
        # Shape only — whether the gathering may carry a name at all depends
        # on its type, which lives in the DB row (checked in the endpoint).
        if value is None:
            raise ValueError("the decedent's name can be corrected, never removed")
        return _clean_decedent_name(value)

    @field_validator("rsvp_list_visibility")
    @classmethod
    def _visibility(cls, value: Optional[RSVPListVisibility]) -> RSVPListVisibility:
        # NOT NULL: the RSVP list always has some visibility — the setting
        # can be changed, never cleared.
        if value is None:
            raise ValueError(
                "rsvp_list_visibility cannot be cleared — choose a visibility"
            )
        return value

    @model_validator(mode="after")
    def _something_to_patch(self) -> "GatheringPatch":
        # A patch is empty when no field was PROVIDED — not when every value
        # is None: under merge-patch semantics an explicit null is a real
        # request (refused above for the three text/enum fields, and THE
        # clear for requires_approval_override — `{"requires_approval_override":
        # null}` has all-None values and is a real patch; a value-based
        # emptiness test would silently reject it, the trap CK-22 pinned).
        if not self.model_fields_set:
            raise ValueError(
                "nothing to update — provide title, memorial_decedent_name, "
                "rsvp_list_visibility, and/or requires_approval_override"
            )
        return self


class OccurrencePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Merge-patch semantics (CK-22): absent means "leave alone", explicit null
    # means "clear" — the clearable set is ends_at, location, and map_url
    # (every one already nullable). starts_at is NOT NULL, so its explicit
    # null is refused below. The endpoint reads model_fields_set to tell the
    # two Nones apart.
    starts_at: Optional[AwareInstant] = None
    ends_at: Optional[AwareInstant] = None
    location: Optional[Text] = None
    map_url: Optional[Text] = None

    @field_validator("starts_at")
    @classmethod
    def _starts_at(cls, value: Optional[AwareDatetime]) -> AwareDatetime:
        # Runs only when the field is present, so this None is an explicit
        # null — and the column is NOT NULL: a date can be moved, not removed.
        if value is None:
            raise ValueError("starts_at cannot be cleared — a date can be moved, not removed")
        return value

    @field_validator("location")
    @classmethod
    def _location(cls, value: Optional[str]) -> Optional[str]:
        # An explicit null passes through as the clear request; a blank stays
        # rejected inside _clean_location — "" is never a second spelling of
        # "no value", and never a clear (CK-20's discipline holds).
        return None if value is None else _clean_location(value)

    @field_validator("map_url")
    @classmethod
    def _map_url(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else _clean_map_url(value)

    @model_validator(mode="after")
    def _something_to_patch(self) -> "OccurrencePatch":
        # Presence, not value: {"location": null} has all-None values and is a
        # real patch (it clears the location). Testing values here would
        # silently reject every explicit-null clear as "empty".
        if not self.model_fields_set:
            raise ValueError("nothing to update — provide at least one field")
        return self


def _occurrence_body(occurrence: Occurrence) -> dict:
    return {
        "id": str(occurrence.id),
        "gathering_id": str(occurrence.gathering_id),
        "starts_at": occurrence.starts_at.isoformat(),
        "ends_at": occurrence.ends_at.isoformat() if occurrence.ends_at else None,
        "location": occurrence.location,
        "map_url": occurrence.map_url,
    }


async def _caller_responses(
    db: AsyncSession, person_id: UUID, occurrence_ids: list[UUID]
) -> dict[UUID, str]:
    """The caller's OWN answer on each of a body's dates (CK-87) — the
    gathering page's answer chip — in ONE statement for every date the body
    carries, never one per date: `{occurrence_id: "yes" | "maybe" | "no"}`,
    a date the caller has not answered simply absent. Matched by the
    caller's PERSON, so a guest's row (no person) never matches anyone.
    Nothing new is disclosed: the caller reads the same answer as `own` from
    `GET /occurrences/{id}/rsvps`."""
    if not occurrence_ids:
        return {}
    rows = await db.execute(
        select(RSVP.occurrence_id, RSVP.response).where(
            RSVP.person_id == person_id, RSVP.occurrence_id.in_(occurrence_ids)
        )
    )
    return {occurrence_id: response.value for occurrence_id, response in rows}


@dataclass(frozen=True)
class HomeFacts:
    """The three facts a gathering body needs beyond its own row, read
    together (CK-76): the host account's kind — the publication ladder's
    backstop fact, None for a hostless (claimable) gathering; the home
    group as the body carries it — `{"id", "name"}`, or None for a
    standalone gathering; and the home group's TEMPLATE —
    `capability_profiles.requires_approval` through
    `groups.capability_profile_id`, rung 3 of the ladder, None where there
    is no group so the rung is passed over exactly as before."""

    host_kind: Optional[AccountKind]
    group: Optional[dict]
    template_default: Optional[bool]


def _group_ref(group_id: Optional[UUID], name: Optional[str]) -> Optional[dict]:
    """`group` on every gathering body: the home group's id and name, or
    null — the two facts a member already reads on the group itself, and
    nothing else about it (never its keeper, its admin or its roster)."""
    return {"id": str(group_id), "name": name} if group_id is not None else None


def _cover_body(gathering: Gathering) -> Optional[dict]:
    """`cover` on every gathering body (CK-83a): `{"source": "photo",
    "media_id", "set_at"}`, or null until an organiser sets one (the empty
    cover is the surface's to draw). From the row the route already holds —
    never a query of its own, so the list stays one statement. NAMING THE
    PHOTOGRAPH IS SAFE HERE, unlike on a group body: it is one of this
    gathering's own published photographs (the set path's rule; cleared the
    moment it stops being published), and everyone who can read the
    gathering — the memory tier — is in the audience its `live` branch
    admits. `set_at` is the cover's version. Who set it rides no body. Also
    api/covers.py's answer to a set.

    AN UPLOADED COVER (CK-83b) reads `{"source": "upload", "set_at"}` and
    NAMES NO ID — the image is reached through the cover URL alone, from its
    own `covers/` keyspace, and the cover image's id is its uploader's
    handle, never a reader's."""
    if gathering.cover_media_id is not None:
        return {
            "source": "photo",
            "media_id": str(gathering.cover_media_id),
            "set_at": gathering.cover_set_at.isoformat(),
        }
    if gathering.cover_image_id is not None:
        return {"source": "upload", "set_at": gathering.cover_set_at.isoformat()}
    return None


def _home_joins(statement):
    """The outer joins every body's facts ride — to `accounts` for the
    host's kind (CK-41), to `groups` for the home group and to
    `capability_profiles` for its template (CK-76) — added to a statement
    whose FROM already has `Gathering`. One shape, three callers: the
    per-row read below, the list's one statement, and (in its own words)
    the worker's step-4 gate read."""
    return (
        statement.outerjoin(Account, Account.id == Gathering.host_account_id)
        .outerjoin(Group, Group.id == Gathering.owning_group_id)
        .outerjoin(CapabilityProfile, CapabilityProfile.id == Group.capability_profile_id)
    )


async def _home_facts(db: AsyncSession, gathering: Gathering) -> HomeFacts:
    """The three facts for one loaded row, in ONE statement (until CK-76
    this was `_host_kind`, one fact in one statement; the group and its
    template ride the same read now). api/media.py's restore reads the
    gate's two facts through this too, so the three places the ladder is
    asked read the same joins."""
    host_kind, group_id, group_name, template = (
        await db.execute(
            _home_joins(
                select(
                    Account.kind, Group.id, Group.name, CapabilityProfile.requires_approval
                ).select_from(Gathering)
            ).where(Gathering.id == gathering.id)
        )
    ).one()
    return HomeFacts(
        host_kind=host_kind, group=_group_ref(group_id, group_name), template_default=template
    )


def _gathering_body(
    gathering: Gathering,
    occurrences: Optional[list[Occurrence]] = None,
    *,
    facts: HomeFacts,
    caller_role: Optional[str],
    caller_view: str,
    caller_responses: Optional[Mapping[UUID, str]] = None,
    outside: Optional[Mapping[str, object]] = None,
) -> dict:
    # The gate, resolved for this body (CK-41): `requires_approval` is the
    # EFFECTIVE value — a plain boolean, the same field every consumer has
    # read since CK-16, so nobody handles a null — and
    # `requires_approval_override` is the host's own setting, null when
    # inherited — the switch CK-44 renders (two-state at the surface: it
    # writes true and null; false is accepted and produced by nothing until
    # rung 2 exists). Since CK-76 the home group's template is a fact too
    # (rung 3): a household group's gathering resolves open from TEMPLATE
    # where a groupless one resolves open from JOIN_SHAPE — the same
    # answer, one rung higher. The resolver's `source` is deliberately NOT
    # exposed: CK-44's accuracy statement turned out not to need it — what
    # the turning-off path has to state is what INHERIT resolves to, which
    # the source does not say when the source is HOST — and it needed
    # nothing today, because every gathering the switch can render on (a
    # person's, privately joined, groupless or in a household group)
    # inherits open. The trigger for exposing the inherited answer here is
    # the share link or rung 2, whichever arrives first
    # (consent-gate-defaults 2.3.0 §8).
    gate = publication.resolve_gathering(
        host_setting=gathering.requires_approval,
        host_kind=facts.host_kind,
        template_default=facts.template_default,
    )
    body = {
        "id": str(gathering.id),
        "gathering_type": gathering.gathering_type.value,
        "title": gathering.title,
        "memorial_decedent_name": gathering.memorial_decedent_name,
        "requires_approval": gate.requires_approval,
        "requires_approval_override": gathering.requires_approval,
        # LOGISTICS, withheld in the memory view (CK-77; the participation
        # record §4 — the RSVP list is logistics, and so is its setting):
        # null, never a default the reader could mistake for the host's
        # choice.
        "rsvp_list_visibility": (
            gathering.rsvp_list_visibility.value if caller_view == VIEW_FULL else None
        ),
        "publication_state": gathering.publication_state.value,
        "created_by_account_id": str(gathering.created_by_account_id),
        "host_account_id": (
            str(gathering.host_account_id) if gathering.host_account_id else None
        ),
        # The home group (CK-76): `{"id", "name"}` for a gathering that
        # belongs to a group, else null — on create, detail, list and
        # patch alike. The id and the name are what every member already
        # reads on the group; nothing else about the group rides here.
        "group": facts.group,
        # The cover (CK-83a) — not logistics, so the memory view carries it
        # too: a member who sees the photographs sees the cover.
        "cover": _cover_body(gathering),
        # What the caller IS to this gathering (CK-68): `host`, `co_host`,
        # or null — a fact about the caller, decided by `is_host` and the
        # co-host row, never re-derived by a consumer from the ids above
        # (a co-host's account id appears in no body). The co-host LIST is
        # not here: it is api/co_hosts.py's, readable by the organisers.
        "caller_role": caller_role,
        # What the caller GETS of this gathering (CK-77): `full` — logistics
        # and memory, the invited tier — or `memory` — the photographs alone,
        # a member only shared with it. A fact about the caller, decided by
        # the loader that admitted them, never re-derived by a consumer.
        "caller_view": caller_view,
        "created_at": gathering.created_at.isoformat(),
        "updated_at": gathering.updated_at.isoformat() if gathering.updated_at else None,
    }
    if occurrences is not None:
        # The dates are LOGISTICS: in the memory view the key is carried and
        # NULL — withheld is not empty (the CK-30 precedent: `[]` would claim
        # a gathering with no dates, a state this product does not have).
        if caller_view == VIEW_FULL:
            # Each date carries the caller's own answer (CK-87): `yes`,
            # `maybe`, `no`, or null where they have not answered — read by
            # the caller of this function in one statement
            # (`_caller_responses`) and handed in, so a body with dates can
            # never forget the read and silently say nobody answered.
            if caller_responses is None:
                raise ValueError("a full-view body with dates needs the caller's answers")
            body["occurrences"] = [
                {**_occurrence_body(o), "caller_response": caller_responses.get(o.id)}
                for o in occurrences
            ]
        else:
            # No dates, so no answers: the memory view carries no
            # `caller_response` anywhere.
            body["occurrences"] = None
    if outside is not None:
        # INVITING PEOPLE OUTSIDE THE GROUP (CK-92): `outside_invitations`,
        # `caller_in_group` and `outside_alert`, on a body for ONE gathering
        # — the detail, the setting route's answer, a create's and a patch's
        # — null on a standalone gathering, and never on a list item or a
        # calendar answer (no caller hands them in there, so those bodies and
        # their statements are unchanged). Not logistics: the memory view
        # carries them too.
        body.update(outside)
    return body


def _list_item(
    gathering: Gathering,
    facts: HomeFacts,
    occurrence_id: Optional[UUID],
    starts_at: Optional[datetime],
    occurrence_count: Optional[int],
    caller_role: Optional[str],
    caller_view: str,
) -> dict:
    """A GET /gatherings item: the gathering body plus the occurrence summary.
    The LIST's own shape, deliberately — the detail body carries full
    occurrences, and overloading one builder with both would couple the two
    surfaces (CK-20). The host's kind, the home group and its template ride
    the list's one statement, and so do the caller's co-host fact (CK-68)
    and invited fact (CK-77): the role and the view are computed from the
    row and those two booleans, never from a second query. In the MEMORY
    view the summary is NULL on both keys — the dates are logistics, and
    withheld is not empty (the CK-30 precedent: 0 would claim a gathering
    with no dates)."""
    item = _gathering_body(gathering, facts=facts, caller_role=caller_role, caller_view=caller_view)
    if caller_view != VIEW_FULL:
        item["next_occurrence"] = None
        item["occurrence_count"] = None
        return item
    item["next_occurrence"] = (
        {"id": str(occurrence_id), "starts_at": starts_at.isoformat()}
        if occurrence_id is not None and starts_at is not None
        else None
    )
    item["occurrence_count"] = occurrence_count if occurrence_count is not None else 0
    return item


# --- the two helpers, named for what they decide (CK-68; co-hosts §5) --------
#
# THE HOST IS SINGULAR AND STAYS THE CONSENT CONTROLLER: `host_account_id`,
# one nullable FK (decisions/2026-09-03-co-hosts.md §1–§2; CK-15 §4). A
# co-host is a ROW BESIDE it — `gathering_co_hosts`, migration 0027 — and
# never a second value in it: replacing the column with a join table would
# have re-opened every decision that rests on the column being singular
# (§2 lists five). Two helpers, and every check in the backend is
# consciously one or the other — the audit §5 called the real work, done at
# CK-68 and listed, one line per check, in reference/backend/api-reference.md:
#
#   is_host          THE RESERVED SET (§4, as amended by two-bins §4):
#                    publication approval in every form — seeing a
#                    `pending` photograph, the queue, publish, decline, the
#                    batch, the review switch — destroying someone else's
#                    photograph (emptying the gathering's bin included), and
#                    adding or removing co-hosts. Never a toggle: a switch
#                    reading "co-host may approve" makes the responsible
#                    party unidentifiable afterwards, which is the one thing
#                    the gate exists to keep.
#   may_administer   THE DELEGABLE SET: the host OR a co-host — editing the
#                    gathering and its occurrences, inviting and revoking,
#                    the full RSVP list and its visibility, taking a
#                    published photograph down, and reading the gathering's
#                    bin and restoring from it (a co-host's restore passes
#                    back through the gate — two-bins §4).
#
# A NULL `host_account_id` — the claimable state (CK-13) — is nobody:
# `is_host` is false for everyone, so nothing reserved can happen on a
# hostless gathering (no queue, no publish, no switch, no co-host
# management). A CO-HOST ROW ON A HOSTLESS GATHERING STILL GRANTS
# `may_administer`: co-hosts §7's first open item, answered provisionally
# here — co-hosts persist when the host relinquishes, because a co-host is
# the likeliest person to want to claim it; the claim flow itself is
# untouched and decides the rest when it is built. §7's second item (may a
# co-host remove another co-host) stays open; the answer built is no
# (api/co_hosts.py).
#
# No bare "admin" in this module (§5): the loaders below are named for the
# set they check — `_gathering_for_organiser` and `_occurrence_for_organiser`
# for the delegable set, `_gathering_for_host` for the reserved one — and
# every route reaches for one or the other on purpose. The SQL forms
# (`co_hosts_gathering`, `administers_gathering`) exist for the WHERE
# clauses that decide which rows are fetched at all (`keeps_gathering`'s
# reason); api/media.py::_moderates IS `administers_gathering` — CK-66's one
# named place, widened exactly as its docstring promised.


def is_host(gathering: Gathering, ctx: AuthContext) -> bool:
    """The reserved set's one question: is the caller THE host? False for
    everyone on a hostless gathering — NULL is the claimable state and
    matches nobody, which is also the fact the publication ladder resolves
    such a gathering open on (nobody could ever approve)."""
    return (
        gathering.host_account_id is not None
        and gathering.host_account_id == ctx.person.account_id
    )


async def is_co_host(db: AsyncSession, gathering_id: UUID, account_id: UUID) -> bool:
    """One lookup on the relation's primary key. Keyed on the ACCOUNT, as
    `host_account_id` is, so the two halves of `may_administer` compare the
    same spine."""
    found = await db.scalar(
        select(GatheringCoHost.gathering_id).where(
            GatheringCoHost.gathering_id == gathering_id,
            GatheringCoHost.account_id == account_id,
        )
    )
    return found is not None


async def may_administer(db: AsyncSession, gathering: Gathering, ctx: AuthContext) -> bool:
    """The delegable set's one question: the host, or a co-host. The host
    half is answered from the loaded row; the co-host half is one lookup,
    made only when the host half is false."""
    return is_host(gathering, ctx) or await is_co_host(db, gathering.id, ctx.person.account_id)


def co_hosts_gathering(account_id: UUID, gathering_id):
    """The co-host half as ONE SQL criterion — TRUE when a co-host row
    names `account_id` on the gathering whose id is `gathering_id` (a
    column expression: `Gathering.id` in the list statement and, through
    `administers_gathering`, the joined `Gathering.id` in the media
    audience). An EXISTS over the relation's primary key: one index probe
    per candidate row."""
    return exists(
        select(GatheringCoHost.gathering_id).where(
            GatheringCoHost.gathering_id == gathering_id,
            GatheringCoHost.account_id == account_id,
        )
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


def _role_from_facts(gathering: Gathering, ctx: AuthContext, *, co_host: bool) -> Optional[str]:
    """`caller_role` from the two facts: the row's host column and the
    caller's co-host fact (already fetched — in the list's one statement).
    The host outranks: a host is never listed as a co-host of their own
    gathering (the relation's invariant — the verifier asserts it and the
    add refuses it), so the order here is a statement, not a tie-break."""
    if is_host(gathering, ctx):
        return ROLE_HOST
    if co_host:
        return ROLE_CO_HOST
    return None


async def _role_of(db: AsyncSession, gathering: Gathering, ctx: AuthContext) -> Optional[str]:
    """`caller_role` for a loaded row — the detail's reader: the host from
    the row, else one lookup for the co-host row."""
    if is_host(gathering, ctx):
        return ROLE_HOST
    return ROLE_CO_HOST if await is_co_host(db, gathering.id, ctx.person.account_id) else None


async def _holds_invitation(db: AsyncSession, person_id: UUID, gathering_id: UUID) -> bool:
    """A person-targeted `gathering_invitations` row — the INVITED place,
    exactly what the product has understood since CK-25. One indexed
    lookup on the partial unique."""
    found = await db.scalar(
        select(GatheringInvitation.id).where(
            GatheringInvitation.person_id == person_id,
            GatheringInvitation.gathering_id == gathering_id,
        )
    )
    return found is not None


async def _holds_place(
    db: AsyncSession, person_id: UUID, gathering_id: UUID, place: MemberPlace
) -> bool:
    """A `gathering_member_places` row of that place (CK-77) — one lookup on
    the relation's primary key. Asked for `shared_with` by the memory
    loader and by nothing else; NEVER asked for `left_out`, which no read
    path opts into (a left-out member sees no trace — the 404 is the same
    404 a stranger draws, one door earlier)."""
    found = await db.scalar(
        select(GatheringMemberPlace.gathering_id).where(
            GatheringMemberPlace.gathering_id == gathering_id,
            GatheringMemberPlace.person_id == person_id,
            GatheringMemberPlace.place == place,
        )
    )
    return found is not None


async def _in_invited_tier(db: AsyncSession, gathering: Gathering, ctx: AuthContext) -> bool:
    """THE INVITED TIER (CK-77): the host, a person holding an invitation
    row, or a co-host — logistics and memory. The host from the row (no
    query); the invitation one lookup; the co-host one more, made only when
    both fail (a co-host holds an invitation by construction — CK-68's
    handle — so the third term admits nobody new today and keeps the tier's
    criterion whole, as the list's co-host term does). Keeping is NOT a
    term: keeping lets no one in (the module docstring)."""
    if is_host(gathering, ctx):
        return True
    # An invitation targets the PERSON; hosting and co-hosting are ACCOUNT
    # facts — the checks live on different spines deliberately.
    if await _holds_invitation(db, ctx.person.id, gathering.id):
        return True
    return await is_co_host(db, gathering.id, ctx.person.account_id)


async def _gathering_for_invited(
    db: AsyncSession, ctx: AuthContext, gathering_id: UUID
) -> Gathering:
    """THE INVITED TIER'S LOADER (CK-77; `_gathering_for_read` from CK-16 to
    CK-77, renamed for the set it admits — the CK-68 idiom): the host, a
    co-host, or a person holding an accepted invitation (CK-25 — an
    invitation grants visibility, nothing more). Logistics and memory: the
    upload intent (the attendee capability's interim audience —
    api/media.py), RSVP read and write (api/rsvps.py) and the publish batch
    take this. THE KEEPER TERM IS GONE: from CK-49b to CK-77 the resolved
    keeper was admitted here (`resolved_keeper_of`), and keeping lets no one
    in (keeping-explained §5.11) — a keeper who is neither host, co-host nor
    invited draws the 404 byte-identical to a missing id, as a stranger
    does, and is still charged for the gathering's photographs. Checked
    against the host/co-host/invitation facts, never creatorship."""
    gathering = await db.get(Gathering, gathering_id)
    if gathering is None or not await _in_invited_tier(db, gathering, ctx):
        raise _not_found()
    return gathering


async def _gathering_for_memory(
    db: AsyncSession, ctx: AuthContext, gathering_id: UUID
) -> tuple[Gathering, str]:
    """THE MEMORY TIER'S LOADER (CK-77): the invited tier, OR a person
    holding a `shared_with` place row — and WHICH, as the view the caller
    gets: `full` for the former, `memory` (the photographs and nothing
    else: no dates, no RSVP setting — the participation record §4) for the
    latter. The detail and the media list take this. A `left_out` row
    admits nothing, and nor does keeping: both draw the 404 byte-identical
    to a missing id. The one place `shared_with` is opted into beside
    api/media.py::_visible_media's `live` branch — a new reader of the
    place table is a new disclosure and is decided, never assumed."""
    gathering = await db.get(Gathering, gathering_id)
    if gathering is None:
        raise _not_found()
    if await _in_invited_tier(db, gathering, ctx):
        return gathering, VIEW_FULL
    if await _holds_place(db, ctx.person.id, gathering.id, MemberPlace.SHARED_WITH):
        return gathering, VIEW_MEMORY
    raise _not_found()


async def _gathering_for_organiser(
    db: AsyncSession, ctx: AuthContext, gathering_id: UUID
) -> Gathering:
    """THE DELEGABLE SET (CK-68): the host or a co-host — `may_administer`.
    Everyone else — an invitee, a keeper, a stranger — draws the gathering
    404 byte-identical to a missing id. Until CK-68 this was
    `_gathering_for_admin`, the host alone; every call site was moved here
    or to `_gathering_for_host` on purpose, and the name says which."""
    gathering = await db.get(Gathering, gathering_id)
    if gathering is None or not await may_administer(db, gathering, ctx):
        raise _not_found()
    return gathering


async def _gathering_for_host(
    db: AsyncSession, ctx: AuthContext, gathering_id: UUID
) -> Gathering:
    """THE RESERVED SET (CK-68): the host alone — `is_host`. A co-host
    draws the same 404 a stranger draws: the route hides, it does not
    refuse (the 404-not-403 posture applied to a person who can READ the
    gathering, exactly as the media 404 is applied to an uploader who can
    see a photograph and may not publish it). api/co_hosts.py's management
    routes use it; the review acts are api/media.py's and test the same
    fact in SQL."""
    gathering = await db.get(Gathering, gathering_id)
    if gathering is None or not is_host(gathering, ctx):
        raise _not_found()
    return gathering


# --- inviting people outside the group (CK-92) ------------------------------
# decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md §5–§7, §11;
# decisions/2026-10-23-joining-a-group-and-co-admins.md §6, §9. A group's
# gathering reaches its members by rows; the setting lets its organisers — or
# the group's admin and co-admins — invite people outside the group by email,
# and the alert tells the members once. ON exactly when
# `gatherings.outside_invitations_since` is set (migration 0037), a column
# read fresh and never off a loaded row (the model's `deferred_raiseload`).


async def may_change_outside_invitations(
    db: AsyncSession, gathering: Gathering, ctx: AuthContext
) -> bool:
    """WHO MAY TURN INVITING PEOPLE OUTSIDE THE GROUP ON OR OFF (CK-92), the
    one question every gate on it asks: the host or a co-host
    (`may_administer` — the gathering's delegable set); or, on a group's
    gathering, the group's admin or a co-admin (`may_administer_group`) WHO
    CAN READ THE GATHERING ON THE MEMORY TIER — invited, a co-host or the
    host, or shared with. Running the group does not reach past a place the
    host chose: an admin or co-admin LEFT OUT of a gathering (the surprise
    is for them) is answered no, so the setting route gives them the 404 a
    stranger draws and they learn nothing (the record §5's admin check).
    Cheapest first: the host from the row, then one lookup per fact, each
    made only when the ones before it fail."""
    if await may_administer(db, gathering, ctx):
        return True
    if gathering.owning_group_id is None:
        return False
    readable = await _in_invited_tier(db, gathering, ctx) or await _holds_place(
        db, ctx.person.id, gathering.id, MemberPlace.SHARED_WITH
    )
    if not readable:
        return False
    group = await db.get(Group, gathering.owning_group_id)
    return group is not None and await may_administer_group(db, group, ctx)


async def _gathering_for_outside_setting(
    db: AsyncSession, ctx: AuthContext, gathering_id: UUID
) -> Gathering:
    """The setting's loader (CK-92): `may_change_outside_invitations`, and
    everyone else — an invited member who runs nothing, the keeper by
    keeping, an outsider, a stranger, a left-out admin — draws the 404
    byte-identical to a missing id. A standalone gathering's host is then
    refused with 409 `not_in_a_group`, AFTER the audience check, so the
    refusal discloses nothing a stranger could not already read."""
    gathering = await db.get(Gathering, gathering_id)
    if gathering is None or not await may_change_outside_invitations(db, gathering, ctx):
        raise _not_found()
    if gathering.owning_group_id is None:
        raise HTTPException(
            409,
            detail={
                "code": NOT_IN_A_GROUP,
                "message": (
                    "this gathering doesn't belong to a group, so anyone can be "
                    "invited to it by email already"
                ),
            },
        )
    return gathering


def _opener_join():
    """The outer join to the person who turned the setting on, whose
    `display_name` is the body's `by` — NULL when nobody did or when their
    account was deleted (an anonymized person names nobody)."""
    return and_(
        Person.id == Gathering.outside_invitations_by_person_id,
        Person.anonymized_at.is_(None),
    )


async def _outside_fields(
    db: AsyncSession,
    gathering: Gathering,
    ctx: AuthContext,
    *,
    may_change: Optional[bool] = None,
) -> dict:
    """The detail body's three fields (CK-92). On a standalone gathering all
    three are null, nothing read. On a group's gathering, ONE statement
    reads the setting fresh, the opener's name, whether the caller holds a
    membership of the group (`caller_in_group` — the membership ROW, as the
    group's read audience reads it) and whether they dismissed the alert at
    or after the setting's stamp; `may_change` is handed in where the
    caller's seat already says it (a create, a patch), else asked.

    `outside_alert` is true exactly when the setting is on, the caller is a
    member of the group, did not turn it on, and holds no dismissal at or
    after the stamp — so never for an outsider, whom no membership row
    names, and back again for everyone after a turn-off and a turn-on (a
    new stamp)."""
    if gathering.owning_group_id is None:
        return {"outside_invitations": None, "caller_in_group": None, "outside_alert": None}
    if may_change is None:
        may_change = await may_change_outside_invitations(db, gathering, ctx)
    person_id = ctx.person.id
    since, by_person_id, by_name, in_group, dismissed = (
        await db.execute(
            select(
                Gathering.outside_invitations_since,
                Gathering.outside_invitations_by_person_id,
                Person.display_name,
                member_of(person_id, Gathering.owning_group_id),
                exists(
                    select(GatheringOutsideAlertDismissal.person_id).where(
                        GatheringOutsideAlertDismissal.gathering_id == Gathering.id,
                        GatheringOutsideAlertDismissal.person_id == person_id,
                        GatheringOutsideAlertDismissal.dismissed_at
                        >= Gathering.outside_invitations_since,
                    )
                ),
            )
            .select_from(Gathering)
            .outerjoin(Person, _opener_join())
            .where(Gathering.id == gathering.id)
        )
    ).one()
    on = since is not None
    return {
        "outside_invitations": {
            "on": on,
            "since": since.isoformat() if on else None,
            "by": by_name if on else None,
            "may_change": may_change,
        },
        "caller_in_group": bool(in_group),
        "outside_alert": bool(on and in_group and by_person_id != person_id and not dismissed),
    }


async def _invited_count(db: AsyncSession, gathering: Gathering) -> int:
    """How many people are invited (CK-103): those holding an invitation row,
    not anonymized, the host's own account aside — one count, one statement.
    A pending invitation is no row here, a member only shared with or left
    out holds none, and a row that names a group is nobody's."""
    return (
        await db.scalar(
            select(func.count())
            .select_from(GatheringInvitation)
            .join(Person, Person.id == GatheringInvitation.person_id)
            .where(
                GatheringInvitation.gathering_id == gathering.id,
                Person.anonymized_at.is_(None),
                Person.account_id.is_distinct_from(gathering.host_account_id),
            )
        )
        or 0
    )


async def _detail_body(
    db: AsyncSession, gathering: Gathering, ctx: AuthContext, view: str
) -> dict:
    """The detail body for a caller the memory tier admitted, in `view` —
    the detail's answer and, since CK-92, the setting route's, so the two
    can never disagree."""
    if view == VIEW_FULL:
        occurrences = list(
            (
                await db.scalars(
                    select(Occurrence)
                    .where(Occurrence.gathering_id == gathering.id)
                    .order_by(Occurrence.starts_at, Occurrence.id)
                )
            ).all()
        )
        caller_role = await _role_of(db, gathering, ctx)
        # The caller's own answer on each date, in one statement (CK-87).
        responses = await _caller_responses(db, ctx.person.id, [o.id for o in occurrences])
        # How many people are invited, for the chat's header (CK-103).
        invited_count = await _invited_count(db, gathering)
    else:
        # Not read at all in the memory view — the body carries the key as
        # null — and a member only shared with is neither host nor co-host;
        # with no dates there are no answers to read (CK-87). How many are
        # invited is withheld too, null and never 0 (CK-103).
        occurrences = []
        caller_role = None
        responses = None
        invited_count = None
    body = _gathering_body(
        gathering,
        occurrences,
        facts=await _home_facts(db, gathering),
        caller_role=caller_role,
        caller_view=view,
        caller_responses=responses,
        outside=await _outside_fields(db, gathering, ctx),
    )
    # This body's alone — no other gathering body carries it (CK-103).
    body["invited_count"] = invited_count
    return body


async def _occurrence_for_organiser(
    db: AsyncSession, ctx: AuthContext, occurrence_id: UUID
) -> tuple[Occurrence, Gathering]:
    """The delegable set, reached through a date — managing occurrences is
    a co-host's (co-hosts §4)."""
    occurrence = await db.get(Occurrence, occurrence_id)
    if occurrence is None:
        raise _not_found()
    gathering = await db.get(Gathering, occurrence.gathering_id)
    if gathering is None or not await may_administer(db, gathering, ctx):
        raise _not_found()
    return occurrence, gathering


async def _sibling_starts(
    db: AsyncSession, gathering_id: UUID, *, excluding: Optional[UUID] = None
) -> list[datetime]:
    query = select(Occurrence.starts_at).where(Occurrence.gathering_id == gathering_id)
    if excluding is not None:
        query = query.where(Occurrence.id != excluding)
    return list((await db.scalars(query)).all())


def _enforce_season_span(
    gathering: Gathering, starts: list[datetime], candidate: datetime
) -> None:
    """The one-year season cap against DB state (occurrence add and date
    move). The create-time half lives in GatheringCreate."""
    if gathering.gathering_type != GatheringType.SEASON:
        return
    all_starts = starts + [candidate]
    span = max(all_starts) - min(all_starts)
    if span > SEASON_MAX_SPAN:
        raise _field_422("starts_at", _season_span_error(span))


@router.post("/gatherings", status_code=201)
async def create_gathering(
    body: GatheringCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One transaction, and the ordering is the point: the gathering, its
    occurrences, and the creator's keeping land together or not at all — a
    gathering must never exist with zero keepers, even transiently.

    IN A GROUP (CK-76; the module docstring): with `group_id`, the caller's
    PERSON must be a member of the group — `member_of`, the person spine
    (CK-45 §3) — else the GROUP's 404, byte-identical to a missing group
    (the existence of a group is not public information; a non-member
    learns nothing, and nothing is written); the group must be a HOUSEHOLD
    (a field-level 422 at `group_id` otherwise — the rung-2 gate's shape;
    unreachable today, every group being one). Then the same one
    transaction writes the gathering WITH `owning_group_id` and WITHOUT a
    keeper of its own — the CHECK forbids both, `keep()` does not run, and
    the group's keeper answers through the resolver from the first row
    (the upload gate charges them; since CK-77 it admits them to NOTHING —
    keeping lets no one in) — the creator as creator and host exactly as
    for a standalone gathering, its occurrences, and EVERY OTHER LIVE
    MEMBER'S PLACE AS A ROW: with neither `invited` nor `left_out`, one
    person-targeted invitation row each, `invited_by_person_id` the creator
    (services/groups.py::invite_group_members — the whole group, CK-76's
    create byte for byte, `invitees_chosen` false); with either list (CK-77;
    the 2026-10-04 record §4), the members in `invited` get that row, the
    members in `left_out` a `left_out` place row, and every other live
    member a `shared_with` place row, `set_by_person_id` the creator
    (services/groups.py::place_group_members), and `invitees_chosen` is
    true. The lists name MEMBERSHIP ids; an entry that is not a live member
    of this group is `not_a_member`, the creator's own is `is_host`, an id
    twice or in both lists is `duplicate` — each an item-level 422 on the
    entry with its stable code, the batch refused whole, nothing written.
    Either list without `group_id` is a 422 at the list. The body's
    `caller_role` is `host` and its `caller_view` `full` either way, and its
    `requires_approval` is resolved through the home group's template (rung
    3) — open, for a household. Without `group_id`, creation is exactly
    today's."""
    account = await db.get(Account, ctx.person.account_id)
    now = datetime.now(timezone.utc)

    if body.group_id is None:
        for field in ("invited", "left_out"):
            if getattr(body, field) is not None:
                raise _field_422(
                    field,
                    "only a gathering created in a group has members to choose from — "
                    "send group_id, or leave the list out",
                )

    group: Optional[Group] = None
    template_default: Optional[bool] = None
    chosen: Optional[tuple[set[UUID], set[UUID]]] = None
    if body.group_id is not None:
        group = await db.get(Group, body.group_id)
        if group is None or not await db.scalar(select(member_of(ctx.person.id, group.id))):
            # One body for "no such group" and "not yours to create in" —
            # the groups router's own 404, so a probe tells them apart by
            # nothing (api/groups.py::_not_found).
            raise _group_not_found()
        if group.group_type != GroupType.HOUSEHOLD:
            raise _field_422("group_id", GROUP_GATHERING_TYPE_GATE_MESSAGE)
        # Rung 3's fact (services/publication.py): the home group's
        # template, read once here for the body — the same join every
        # later body's `_home_facts` makes.
        template_default = await db.scalar(
            select(CapabilityProfile.requires_approval).where(
                CapabilityProfile.id == group.capability_profile_id
            )
        )
        if body.invited is not None or body.left_out is not None:
            chosen = await _resolve_chosen_members(db, group, ctx, body.invited, body.left_out)

    gathering = Gathering(
        created_by_account_id=account.id,
        host_account_id=account.id,
        # The belongs-to link (CK-76), or NULL for a standalone gathering.
        # Written here and nowhere else: a gathering never moves between
        # groups and never gains one later.
        owning_group_id=group.id if group is not None else None,
        # The host's choice, as a fact (CK-77): true when either list came,
        # false for the whole-group create and for a standalone gathering
        # (the CHECK insists). Set explicitly — the CK-16 discipline — though
        # the server default says the same for a writer that does not know
        # about choosing.
        invitees_chosen=chosen is not None,
        gathering_type=body.gathering_type,
        title=body.title,
        memorial_decedent_name=body.memorial_decedent_name,
        # `requires_approval` is deliberately NOT set (CK-41): the column is
        # NULL — nobody has decided — and the publication ladder answers at
        # publish time. Writing anything here, true OR false, would freeze
        # the answer at create and defeat inheritance; the column has no
        # server default to fall back on either. This is the inversion of
        # decision 22's set-it-explicitly discipline, on purpose (decision
        # 33) — do not "fix" it back.
        #
        # Explicit, by contrast (CK-27): the visibility column's server
        # default exists for 0012's backfill and is never relied on.
        # INVITEES suits a private family gathering — the counts on an
        # RSVP disclose household composition, so the default is not
        # broader; type-derived defaults belong to the presets work.
        rsvp_list_visibility=RSVPListVisibility.INVITEES,
        # The gathering itself is live; requires_approval governs
        # contributions WITHIN it, not its own visibility.
        publication_state=PublicationState.LIVE,
    )
    db.add(gathering)
    await db.flush()

    occurrences = [
        Occurrence(
            gathering_id=gathering.id,
            starts_at=o.starts_at,
            ends_at=o.ends_at,
            location=o.location,
            map_url=o.map_url,
        )
        for o in body.occurrences
    ]
    db.add_all(occurrences)

    if group is None:
        # Creator = first keeper + host together (keeper record §9.2).
        # keep() flushes; the single commit below is what makes the whole
        # birth atomic.
        await keep(db, account, gathering, now=now)
    else:
        # A group gathering has NO keeper of its own (the CHECK; keeper
        # record v2 §3.1) — the group's keeper answers through the
        # resolver — and every other live member's PLACE is a row, in this
        # same transaction (the archive record §6.1). The creator, the
        # host, needs no row.
        await db.flush()
        if chosen is None:
            # The whole group invited (CK-76; the record §4's default).
            await invite_group_members(
                db,
                gathering_id=gathering.id,
                group_id=group.id,
                invited_by_person_id=ctx.person.id,
            )
        else:
            # The host chose (CK-77): the invited by invitation row, the
            # left out by a place row, and the rest shared with.
            invited_people, left_out_people = chosen
            await place_group_members(
                db,
                gathering_id=gathering.id,
                group_id=group.id,
                chooser_person_id=ctx.person.id,
                invited_person_ids=invited_people,
                left_out_person_ids=left_out_people,
            )
    await db.commit()

    occurrences.sort(key=lambda o: o.starts_at)
    return _gathering_body(
        gathering,
        occurrences,
        facts=HomeFacts(
            host_kind=account.kind,
            group=_group_ref(group.id, group.name) if group is not None else None,
            template_default=template_default,
        ),
        caller_role=ROLE_HOST,
        caller_view=VIEW_FULL,
        # A gathering made a moment ago has its outside invitations off,
        # its creator (a member — the create refuses anyone else) may turn
        # them on, and nobody has an alert: literal, nothing read (CK-92).
        outside=(
            {
                "outside_invitations": {
                    "on": False,
                    "since": None,
                    "by": None,
                    "may_change": True,
                },
                "caller_in_group": True,
                "outside_alert": False,
            }
            if group is not None
            else {"outside_invitations": None, "caller_in_group": None, "outside_alert": None}
        ),
        # Nobody has answered a date that did not exist a moment ago: every
        # date carries null, and nothing is read to say so (CK-87).
        caller_responses={},
    )


def _list_422(field: str, index: int, code: str, message: str) -> HTTPException:
    """An item-level 422 on one entry of the create's `invited` or
    `left_out` list (CK-77) — `["body", <list>, <index>]`, carrying a STABLE
    CODE beside the message (the CK-68 co-host shape; the frontend switches
    on the code, never the wording). The batch is refused whole: nothing is
    written on any refusal."""
    return HTTPException(
        422,
        detail=[
            {"loc": ["body", field, index], "msg": message, "type": "value_error", "code": code}
        ],
    )


async def _resolve_chosen_members(
    db: AsyncSession,
    group: Group,
    ctx: AuthContext,
    invited: Optional[list[UUID]],
    left_out: Optional[list[UUID]],
) -> tuple[set[UUID], set[UUID]]:
    """The create's two lists of MEMBERSHIP ids, checked and turned into two
    sets of PERSON ids for services/groups.py::place_group_members. Each
    entry must name a LIVE membership of THIS group (a membership of another
    group, a missing id and a member who deleted their account are all
    `not_a_member` — one code, so a probe learns nothing about other
    groups), must not be the creator's own (`is_host` — the host has no
    place), and must appear once across both lists (`duplicate`). The first
    offending entry draws the item-level 422; nothing is written. With
    `invited` absent and `left_out` present, every live member not left out
    is invited."""
    named = [*(invited or []), *(left_out or [])]
    members = {
        membership_id: person_id
        for membership_id, person_id in (
            await db.execute(
                select(Membership.id, Membership.person_id)
                .join(Person, Person.id == Membership.person_id)
                .where(
                    Membership.group_id == group.id,
                    Membership.id.in_(named),
                    Person.anonymized_at.is_(None),
                )
            )
        ).all()
    }
    seen: set[UUID] = set()

    def people_of(field: str, ids: Optional[list[UUID]]) -> set[UUID]:
        people: set[UUID] = set()
        for index, membership_id in enumerate(ids or []):
            if membership_id in seen:
                raise _list_422(field, index, DUPLICATE, "that member is listed twice")
            seen.add(membership_id)
            person_id = members.get(membership_id)
            if person_id is None:
                raise _list_422(field, index, NOT_A_MEMBER, "nobody is a member of this group by that id")
            if person_id == ctx.person.id:
                raise _list_422(
                    field, index, IS_HOST, "you host this gathering — you don't need a place on it"
                )
            people.add(person_id)
        return people

    invited_people = people_of("invited", invited)
    left_out_people = people_of("left_out", left_out)
    if invited is None:
        # `left_out` alone: everyone else is invited.
        every_other = set(
            (
                await db.scalars(
                    select(Membership.person_id)
                    .join(Person, Person.id == Membership.person_id)
                    .where(
                        Membership.group_id == group.id,
                        Membership.person_id != ctx.person.id,
                        Person.anonymized_at.is_(None),
                    )
                )
            ).all()
        )
        invited_people = every_other - left_out_people
    return invited_people, left_out_people


def _list_statement(ctx: AuthContext, now: datetime):
    """THE LIST'S ONE STATEMENT — the read audience's gatherings with their
    occurrence summary, newest first (CK-20's shape; the audience widened
    at CK-25 to invitees and at CK-76 to the host and co-hosts). Two
    callers: `GET /gatherings` as it stands, and `GET /groups/{id}/
    gatherings` with one more WHERE term — the same rows in the same shape,
    narrowed to one group. Returns a select; each caller executes it once
    (the CK-20 statement-count pin)."""
    account_id = ctx.person.account_id
    upcoming = Occurrence.starts_at >= now
    # One row per gathering: upcoming rows outrank past ones, the earliest
    # upcoming wins among those (the CASE key is NULL for past rows), and the
    # latest past wins when nothing is upcoming.
    lead = (
        select(
            Occurrence.gathering_id.label("gathering_id"),
            Occurrence.id.label("occurrence_id"),
            Occurrence.starts_at.label("starts_at"),
            func.count()
            .over(partition_by=Occurrence.gathering_id)
            .label("occurrence_count"),
        )
        .distinct(Occurrence.gathering_id)
        .order_by(
            Occurrence.gathering_id,
            upcoming.desc(),
            case((upcoming, Occurrence.starts_at)).asc(),
            Occurrence.starts_at.desc(),
            Occurrence.id,
        )
        .subquery("lead_occurrence")
    )
    # The caller's co-host fact and invited fact, as columns of the same one
    # statement (CK-68; CK-77): `caller_role` and `caller_view` on every item
    # with no second query — the host half is the row's own
    # `host_account_id`, already fetched. Each EXISTS is a term of the
    # WHERE too (below).
    co_hosted = co_hosts_gathering(account_id, Gathering.id)
    invited_person = exists(
        select(GatheringInvitation.id).where(
            GatheringInvitation.person_id == ctx.person.id,
            GatheringInvitation.gathering_id == Gathering.id,
        )
    )
    # The memory tier's fourth term (CK-77): a `shared_with` place row. NEVER
    # `left_out` — no read path opts into it, so a left-out member's
    # gathering is absent from this list exactly as a stranger's is.
    shared_with = exists(
        select(GatheringMemberPlace.gathering_id).where(
            GatheringMemberPlace.person_id == ctx.person.id,
            GatheringMemberPlace.gathering_id == Gathering.id,
            GatheringMemberPlace.place == MemberPlace.SHARED_WITH,
        )
    )
    # THE AUDIENCE IS THE MEMORY TIER'S (CK-77): invited OR host OR co-host OR
    # shared with. The host term closes the gap CK-68 recorded (CK-76) — a
    # host who is not the keeper did not see their own gathering — which a
    # group gathering made real: its creator is neither its keeper (the
    # group's is) nor an invitee. The co-host term is its companion: a
    # co-host holds an accepted invitation by construction (CK-68's handle),
    # so it admits nobody new today and keeps the criterion the tier's
    # whole. THE KEEPER TERM IS GONE (CK-77): from CK-49b to CK-77
    # `keeps_gathering` stood here, and keeping lets no one in. Four terms,
    # one WHERE, one statement.
    hosted = Gathering.host_account_id == account_id
    statement = (
        select(
            Gathering,
            Account.kind,
            Group.id,
            Group.name,
            CapabilityProfile.requires_approval,
            lead.c.occurrence_id,
            lead.c.starts_at,
            lead.c.occurrence_count,
            co_hosted.label("co_host"),
            invited_person.label("invited"),
        )
        # Outer join is defensive only: creation requires an occurrence and
        # the last one is undeletable, so a NULL next_occurrence should not
        # occur — but the list must not silently drop a row if it ever does.
        .outerjoin(lead, lead.c.gathering_id == Gathering.id)
    )
    # The host's kind for the publication ladder (CK-41) — a hostless
    # gathering reads NULL — and, since CK-76, the home group's id and name
    # for `group` and its template for rung 3, every one an outer join in
    # the same one statement; a standalone gathering reads NULL for all.
    return (
        _home_joins(statement)
        .where(or_(invited_person, hosted, co_hosted, shared_with))
        .order_by(Gathering.created_at.desc(), Gathering.id)
    )


def _view_from_facts(gathering: Gathering, ctx: AuthContext, *, co_host: bool, invited: bool) -> str:
    """`caller_view` from the facts the list's one statement fetched (CK-77):
    `full` for the invited tier — the host (the row's column), a co-host or
    an invitee (the two EXISTS columns) — else `memory`, because the WHERE
    admitted the row and the only other way in is a `shared_with` row."""
    if is_host(gathering, ctx) or co_host or invited:
        return VIEW_FULL
    return VIEW_MEMORY


def _list_items(rows, ctx: AuthContext) -> list[dict]:
    return [
        _list_item(
            gathering,
            HomeFacts(
                host_kind=host_kind,
                group=_group_ref(group_id, group_name),
                template_default=template,
            ),
            occurrence_id,
            starts_at,
            occurrence_count,
            _role_from_facts(gathering, ctx, co_host=co_host),
            _view_from_facts(gathering, ctx, co_host=co_host, invited=invited),
        )
        for (
            gathering,
            host_kind,
            group_id,
            group_name,
            template,
            occurrence_id,
            starts_at,
            occurrence_count,
            co_host,
            invited,
        ) in rows
    ]


@router.get("/gatherings")
async def list_gatherings(
    # Served before the current terms are accepted (CK-112): the terms
    # screen's Download your photos lists the gatherings from here.
    ctx: AuthContext = Depends(get_auth_context_before_terms),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The gatherings the caller holds an accepted INVITATION to (CK-25 —
    without the invited half an invitee could reach a gathering only through
    the emailed link, forever), HOSTS or CO-HOSTS (CK-76 — the host term
    closes the CK-68 gap, which a group gathering's creator fell through),
    or is SHARED WITH (CK-77 — the memory tier, `caller_view` `memory` with
    the summary null), newest first — each with an occurrence summary
    (CK-20): `next_occurrence` is the earliest occurrence at or after now,
    or, when every date has passed, the latest past one (the
    next-or-most-recent rule — a display decision that lives HERE so the list
    view needs no per-gathering detail fetch), plus `occurrence_count`; and
    since CK-76 `group`, the home group's id and name or null. NOT what the
    caller merely KEEPS (CK-77 — keeping lets no one in; from CK-49b to
    CK-77 it was): a keeper who is none of the four finds nothing here.

    ONE query, deliberately: the lead occurrence and the count come from a
    DISTINCT ON subquery with a window count, joined to the caller's
    gatherings (the four audience terms via EXISTS and the row's own host
    column, which also dedupes a person who is several of them) — moving
    CK-17's client-side N+1 into a server-side loop would not have been a
    fix (pinned by a query-count test)."""
    rows = (await db.execute(_list_statement(ctx, datetime.now(timezone.utc)))).all()
    return {"gatherings": _list_items(rows, ctx)}


@router.get("/groups/{group_id}/gatherings")
async def list_group_gatherings(
    group_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """THE GROUP'S GATHERINGS (CK-76): for a member of the group — the
    group's read audience, `_group_for_read` (a member or the admin);
    everyone else draws the group's 404 byte-identical to a missing group.
    The gatherings that BELONG TO the group (`owning_group_id`) that the
    caller can read — the list's own criterion, invited OR host OR co-host
    OR shared with, ANDed with the group — in the list's item shape, ordered
    as the list is, in ONE statement: `_list_statement` with one more WHERE
    term. A member SHARED WITH a gathering finds it here in the memory view;
    a member LEFT OUT of one does not find it here at all (CK-77 — no trace,
    the group's own list included), and nor does the group's keeper by
    keeping. A gathering the group was merely INVITED to (a group-targeted
    invitation row) is not the group's and is not here."""
    group = await _group_for_read(db, ctx, group_id)
    statement = _list_statement(ctx, datetime.now(timezone.utc)).where(
        Gathering.owning_group_id == group.id
    )
    rows = (await db.execute(statement)).all()
    return {"gatherings": _list_items(rows, ctx)}


@router.get("/gatherings/{gathering_id}")
async def get_gathering(
    gathering_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The detail — THE MEMORY TIER (CK-77): the host, a co-host and an
    invitee read the full body; a member only shared with reads the memory
    view — `caller_view` `memory`, `occurrences` and `rsvp_list_visibility`
    null (the dates and the RSVP setting are logistics; withheld is not
    empty), everything else as the full body. A left-out member, a keeper by
    keeping and a stranger each draw the 404 byte-identical to a missing
    id."""
    gathering, view = await _gathering_for_memory(db, ctx, gathering_id)
    return await _detail_body(db, gathering, ctx, view)


@router.patch("/gatherings/{gathering_id}")
async def patch_gathering(
    gathering_id: UUID,
    body: GatheringPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    gathering = await _gathering_for_organiser(db, ctx, gathering_id)
    # Merge patch (CK-22): a field applies iff it was PRESENT in the body.
    # None of the three text/enum fields is clearable (the model refuses
    # explicit null), so a provided value is always non-None for them; the
    # override is the exception, and None there IS the request.
    provided = body.model_fields_set
    if "requires_approval_override" in provided and not is_host(gathering, ctx):
        # THE PATCH IS FIELD-LEVEL (CK-68): every other field on this model
        # is delegable and a co-host's value applies; the review switch is
        # the consent gate's (co-hosts §4 — reserved, never a toggle), and
        # a co-host sending it draws a 422 ON THAT FIELD, never a silent
        # drop — and the whole request is refused, nothing else in the
        # body applied (the CK-34 batch precedent: a partial apply the
        # caller cannot see is worse than a refusal). On a HOSTLESS
        # gathering nobody is host, so nobody may flip it.
        raise _field_422(
            "requires_approval_override",
            "only the host decides whether photos are reviewed before they're "
            "published — a co-host can't change it",
        )
    if "requires_approval_override" in provided:
        # The host's switch (CK-44): rung 1 of the publication ladder,
        # written by a person for the first time in the column's life.
        # True gates, False opens, None clears to inherit. THE HOST'S
        # ALONE — the one reserved field on this surface (CK-68), checked
        # just above; `_gathering_for_organiser` admitted a co-host to the
        # rest. Nothing here touches a media row: turning
        # review off publishes nothing that was waiting (the-hosts-review
        # §13), and the worker reads this column at publish time, never
        # from a snapshot, so the next `ready` sees the new answer.
        gathering.requires_approval = body.requires_approval_override
    if "memorial_decedent_name" in provided:
        # The type-dependent half of the memorial gate needs the row: only a
        # memorial carries a decedent name (the CHECK would fire as a 500
        # otherwise). A memorial's name can be corrected, never removed.
        if gathering.gathering_type != GatheringType.MEMORIAL:
            raise _field_422(
                "memorial_decedent_name", "only a memorial carries a decedent's name"
            )
        gathering.memorial_decedent_name = body.memorial_decedent_name
    if "title" in provided:
        gathering.title = body.title
    if "rsvp_list_visibility" in provided:
        # The host's list-visibility choice (CK-27) — delegable since CK-68
        # ("set its visibility", co-hosts §4), like every field here but the
        # switch above; the model already refused an explicit null.
        gathering.rsvp_list_visibility = body.rsvp_list_visibility
    gathering.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return _gathering_body(
        gathering,
        facts=await _home_facts(db, gathering),
        # The organiser loader admitted the caller: the host, or else a
        # co-host — no second lookup, and the full view by construction.
        caller_role=ROLE_HOST if is_host(gathering, ctx) else ROLE_CO_HOST,
        caller_view=VIEW_FULL,
        outside=await _outside_fields(db, gathering, ctx, may_change=True),
    )


@router.post("/gatherings/{gathering_id}/occurrences", status_code=201)
async def add_occurrence(
    gathering_id: UUID,
    body: OccurrenceIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    gathering = await _gathering_for_organiser(db, ctx, gathering_id)
    starts = await _sibling_starts(db, gathering.id)
    _enforce_season_span(gathering, starts, body.starts_at)
    occurrence = Occurrence(
        gathering_id=gathering.id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        location=body.location,
        map_url=body.map_url,
    )
    db.add(occurrence)
    await db.commit()
    return _occurrence_body(occurrence)


@router.patch("/occurrences/{occurrence_id}")
async def patch_occurrence(
    occurrence_id: UUID,
    body: OccurrencePatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    occurrence, gathering = await _occurrence_for_organiser(db, ctx, occurrence_id)
    # Merge patch (CK-22): a field applies iff it was PRESENT in the body —
    # an absent field leaves the stored value alone, and an explicit null on
    # ends_at/location/map_url clears it (writes NULL, never ""; the blank
    # rejection in the validators is untouched). starts_at can never arrive
    # as null (the model refuses it), so a provided one is always a real move.
    provided = body.model_fields_set
    if "starts_at" in provided:
        # Moving a date is the third way a season's span can grow; the cap is
        # a property of the gathering, so it holds here exactly as it does at
        # create and at add.
        starts = await _sibling_starts(db, gathering.id, excluding=occurrence.id)
        _enforce_season_span(gathering, starts, body.starts_at)
        occurrence.starts_at = body.starts_at
    if "ends_at" in provided:
        occurrence.ends_at = body.ends_at
    if "location" in provided:
        occurrence.location = body.location
    if "map_url" in provided:
        occurrence.map_url = body.map_url
    await db.commit()
    return _occurrence_body(occurrence)


@router.delete("/occurrences/{occurrence_id}", status_code=204)
async def delete_occurrence(
    occurrence_id: UUID,
    confirm: bool = False,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove a date. Two refusals live here, and they are deliberately
    machine-distinguishable (CK-30) — the frontend must know which one it is
    holding without parsing prose:

    - The last-occurrence rule: a 422 field error (the shape it has had since
      CK-16), and NEVER confirmable. It runs first, before anything reads
      `confirm`, so no flag can reach past it — a host confirming their way
      through the RSVP warning must never accidentally delete the only date.
    - The RSVP warning: a date somebody has answered refuses ONCE with a 409
      carrying the stable marker `confirmation_required` and the count of
      answers that would be discarded; repeating the request with
      `?confirm=true` proceeds. Refusing outright would leave a host no way
      to remove a date short of deleting the whole gathering; cascading
      silently would destroy answers CK-27 deliberately preserved by shipping
      no RSVP delete endpoint. So the host is told what they are about to
      destroy, and then allowed to destroy it — the RSVPs (and, transitively,
      their companions) go with the date via the 0015 FK. A date with no
      answers needs no confirmation and deletes as it always has.
    """
    occurrence, gathering = await _occurrence_for_organiser(db, ctx, occurrence_id)
    remaining = await _sibling_starts(db, gathering.id, excluding=occurrence.id)
    if not remaining:
        # A gathering with no dates is not a state this product has.
        raise _field_422(
            "occurrence_id", "a gathering keeps at least one occurrence", where="path"
        )
    rsvp_count = (
        await db.execute(
            select(func.count())
            .select_from(RSVP)
            .where(RSVP.occurrence_id == occurrence.id)
        )
    ).scalar_one()
    if rsvp_count and not confirm:
        # The count is people, not rows, to the reader: one row per answerer.
        # Disclosed to the organisers only — the host or a co-host, the auth
        # gate above — who always see the full RSVP list in every visibility
        # mode anyway (CK-68).
        noun = "person has" if rsvp_count == 1 else "people have"
        raise HTTPException(
            409,
            detail={
                "code": CONFIRMATION_REQUIRED,
                "rsvp_count": rsvp_count,
                "message": (
                    f"{rsvp_count} {noun} answered for this date; removing it "
                    "discards their answers — repeat the request with "
                    "confirm=true to proceed"
                ),
            },
        )
    await db.delete(occurrence)
    await db.commit()


# --- the places: who is invited, shared with, left out (CK-77) --------------------
#
# The host's choice, after create, as a surface — DELEGABLE (the host or a
# co-host, `may_administer`; the 2026-10-04 record §4: "delegable like every
# invitation act"). Two routes on a GROUP gathering: the member list with
# each member's place, and one PUT per member. A standalone gathering has no
# members to place and answers 409 `not_in_a_group`; everyone who is not an
# organiser draws the gathering's 404 byte-identical to a missing id — the
# posture of every organiser route. Display names and the membership handle
# only (CK-75's member list rule): never an email, a person id or an account
# id. Nothing here logs.


class PlaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    place: PlaceChoice


def _require_group(gathering: Gathering) -> None:
    if gathering.owning_group_id is None:
        raise HTTPException(
            409,
            detail={
                "code": NOT_IN_A_GROUP,
                "message": "this gathering doesn't belong to a group, so it has no members to place",
            },
        )


def _place_refusal(code: str, message: str) -> HTTPException:
    """A 409 with a stable code (the CK-34 confirm shape): the move is
    refused and nothing is written."""
    return HTTPException(409, detail={"code": code, "message": message})


def _places_statement(gathering: Gathering):
    """ONE statement over the group's live members — each with their place
    on this gathering and whether they co-host it — excluding the host's own
    membership (the host has no place; a hostless gathering excludes
    nobody). The invitation row and the place row are each an outer
    correlated read; a co-host is an EXISTS on the account spine."""
    invited = exists(
        select(GatheringInvitation.id).where(
            GatheringInvitation.gathering_id == gathering.id,
            GatheringInvitation.person_id == Membership.person_id,
        )
    ).label("invited")
    place = (
        select(GatheringMemberPlace.place)
        .where(
            GatheringMemberPlace.gathering_id == gathering.id,
            GatheringMemberPlace.person_id == Membership.person_id,
        )
        .scalar_subquery()
        .label("place")
    )
    co_host = exists(
        select(GatheringCoHost.gathering_id).where(
            GatheringCoHost.gathering_id == gathering.id,
            GatheringCoHost.account_id == Person.account_id,
        )
    ).label("co_host")
    statement = (
        select(Membership.id, Person.display_name, invited, place, co_host)
        .join(Person, Person.id == Membership.person_id)
        .where(Membership.group_id == gathering.owning_group_id, Person.anonymized_at.is_(None))
        .order_by(Membership.created_at, Membership.id)
    )
    if gathering.host_account_id is not None:
        statement = statement.where(Person.account_id != gathering.host_account_id)
    return statement


def _place_entry(membership_id: UUID, display_name: Optional[str], invited: bool, place, co_host: bool) -> dict:
    """One member's entry: the handle, the name, the place — `invited` |
    `shared_with` | `left_out` | null (a live member with no row of either
    kind, who sees nothing) — and the co-host flag, which says why a move
    away from invited would be refused."""
    if invited:
        resolved: Optional[str] = PLACE_INVITED
    elif place is not None:
        resolved = place.value if isinstance(place, MemberPlace) else str(place)
    else:
        resolved = None
    return {
        "membership_id": str(membership_id),
        "display_name": display_name,
        "place": resolved,
        "co_host": bool(co_host),
    }


@router.get("/gatherings/{gathering_id}/places")
async def list_places(
    gathering_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """WHO STANDS WHERE on a group gathering — the organisers' list (the host
    or a co-host; everyone else the gathering 404). **200**
    `{"invitees_chosen", "members": [{"membership_id", "display_name",
    "place", "co_host"}, …]}`: one entry per live member of the gathering's
    group except the host, in joining order — the handle every member
    already reads (CK-75), a display name, the place (`invited` |
    `shared_with` | `left_out` | null — no row of either kind), and whether
    they co-host; never an email, a person id or an account id. ONE
    statement. A standalone gathering is 409 `not_in_a_group`."""
    gathering = await _gathering_for_organiser(db, ctx, gathering_id)
    _require_group(gathering)
    rows = (await db.execute(_places_statement(gathering))).all()
    return {
        "invitees_chosen": gathering.invitees_chosen,
        "members": [_place_entry(*row) for row in rows],
    }


@router.put("/gatherings/{gathering_id}/places/{membership_id}")
async def put_place(
    gathering_id: UUID,
    membership_id: UUID,
    body: PlaceIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """CHANGE ONE MEMBER'S PLACE — delegable (the host or a co-host). The
    member is named by their MEMBERSHIP id in this gathering's group; an id
    that is not a live membership of that group draws CK-75's member 404
    (one body for "no such member" and "a member of some other group").

    TO INVITED: the invitation row is written (`invited_by_person_id` the
    caller) if the member holds none, and any place row is deleted —
    `invitees_chosen` does not move (once chosen, chosen). TO SHARED WITH or
    LEFT OUT: the place row is written or changed (`set_by_person_id` the
    caller; `updated_at` stamped when the place CHANGES), the invitation
    row is deleted, and `invitees_chosen` is set true. Idempotent: asking
    for the place a member already holds writes nothing and answers 200.
    Two organisers moving the same member at once both read the place
    that holds: each row is written as an INSERT … ON CONFLICT (CK-77.1),
    so the writes cannot conflict and nothing here is caught.

    THE GATHERING'S ROW LOCK FIRST (CK-92.1): `_lock_setting`, taken right
    after the group check and before anything the writes depend on is read
    — the member, `_holds_invitation`, `is_co_host`, the answered check — so
    a place change and an emailed invitation's acceptance on this gathering
    take turns, each finding the other's committed rows, and a person ends
    with one place. The lock is the gathering's row alone (no photograph,
    no cover image), the order every other taker keeps. A refusal after it
    raises with no commit; the session's close lets it go.

    REFUSED, each with a stable code and nothing written: 409 `is_co_host`
    — a co-host stays invited (CK-68's handle is their invitation row;
    remove them as a co-host first); 409 `has_answered` — a member who has
    answered any of the gathering's dates stays invited (their answer can't
    be deleted, CK-27, and a roster showing an answer from someone who can
    no longer see the gathering is worse than the refusal); 422 `is_host`
    on the path's `membership_id` — the host's own membership has no place;
    409 `not_in_a_group` — a standalone gathering. **200** with the
    member's entry, the list's item shape."""
    gathering = await _gathering_for_organiser(db, ctx, gathering_id)
    _require_group(gathering)
    await _lock_setting(db, gathering.id)
    found = (
        await db.execute(
            select(Membership, Person)
            .join(Person, Person.id == Membership.person_id)
            .where(
                Membership.id == membership_id,
                Membership.group_id == gathering.owning_group_id,
                Person.anonymized_at.is_(None),
            )
        )
    ).first()
    if found is None:
        raise _no_such_member()
    membership, person = found
    if gathering.host_account_id is not None and person.account_id == gathering.host_account_id:
        raise HTTPException(
            422,
            detail=[
                {
                    "loc": ["path", "membership_id"],
                    "msg": "the host runs this gathering and has no place on it",
                    "type": "value_error",
                    "code": IS_HOST,
                }
            ],
        )
    now = datetime.now(timezone.utc)
    was_hidden = await hidden_now(db, gathering.id)
    # THE WRITES CANNOT CONFLICT, SO NOTHING HERE IS CAUGHT (CK-77.1). Two
    # organisers moving the same member at once used to meet the primary key
    # or the partial unique at the DELETE below — autoflush carries a
    # pending add into the next statement, so the conflict surfaced THERE,
    # outside a `try` that wrapped only the commit — and the second answered
    # 500 (reproduced on the deploy, 2026-10-25). Each row is now written as
    # an INSERT … ON CONFLICT: the state asked for is the state that holds,
    # whoever wrote it first, and no backstop is needed. Nothing is read
    # after a rollback, because nothing rolls back.
    if body.place == PLACE_INVITED:
        if not await _holds_invitation(db, person.id, gathering.id):
            await db.execute(
                pg_insert(GatheringInvitation)
                .values(
                    gathering_id=gathering.id,
                    person_id=person.id,
                    # Provenance: who invited them — the organiser who moved
                    # them, exactly as the create path writes the creator.
                    invited_by_person_id=ctx.person.id,
                )
                # The person-target partial unique: a concurrent move to
                # invited wrote the row first, and that row stands.
                .on_conflict_do_nothing(
                    index_elements=["gathering_id", "person_id"],
                    index_where=GatheringInvitation.person_id.is_not(None),
                )
            )
        await db.execute(
            delete(GatheringMemberPlace).where(
                GatheringMemberPlace.gathering_id == gathering.id,
                GatheringMemberPlace.person_id == person.id,
            )
        )
    else:
        # A co-host cannot be moved away from invited: the relation's handle
        # is their invitation row (CK-68), and an organiser who cannot read
        # the gathering is a contradiction. Remove them as a co-host first.
        if await is_co_host(db, gathering.id, person.account_id):
            raise _place_refusal(
                IS_CO_HOST,
                "a co-host stays invited — remove them as a co-host first",
            )
        # A member who has answered any of this gathering's dates stays
        # invited: no answer can be deleted (CK-27, deliberately), and a
        # roster carrying an answer from someone who can no longer see the
        # gathering would be worse than this refusal.
        answered = await db.scalar(
            select(RSVP.id)
            .join(Occurrence, Occurrence.id == RSVP.occurrence_id)
            .where(Occurrence.gathering_id == gathering.id, RSVP.person_id == person.id)
            .limit(1)
        )
        if answered is not None:
            raise _place_refusal(
                HAS_ANSWERED,
                "they've answered for one of this gathering's dates, so they stay invited",
            )
        place = MemberPlace(body.place)
        await db.execute(
            pg_insert(GatheringMemberPlace)
            .values(
                gathering_id=gathering.id,
                person_id=person.id,
                place=place,
                set_by_person_id=ctx.person.id,
            )
            # A row already there — this organiser's earlier move, or a
            # concurrent one — changes only when the PLACE changes: the
            # chooser and the stamp move with it (`updated_at` means "the
            # place changed"), and an identical place writes nothing.
            .on_conflict_do_update(
                index_elements=["gathering_id", "person_id"],
                set_={"place": place, "set_by_person_id": ctx.person.id, "updated_at": now},
                where=GatheringMemberPlace.place != place,
            )
        )
        await db.execute(
            delete(GatheringInvitation).where(
                GatheringInvitation.gathering_id == gathering.id,
                GatheringInvitation.person_id == person.id,
            )
        )
        # The gathering's chat went with the invitation (neither the host nor
        # a co-host reaches here), and so does what they kept in it.
        await end_chat_access(db, person.id, gathering.id)
        # Once chosen, chosen: any move away from invited says the host
        # chose, and nothing sets it back.
        gathering.invitees_chosen = True
    # Whether it is hidden from anyone is what the group's chat shows of it
    # (CK-117): a send holds this same row, so a message is stamped with what
    # is so either before this or after it.
    await note_shown_again(db, gathering.id, was_hidden)
    await db.commit()
    entry = (
        await db.execute(_places_statement(gathering).where(Membership.id == membership.id))
    ).one()
    return _place_entry(*entry)


# --- the outside-invitations routes (CK-92) --------------------------------


class OutsideInvitationsIn(BaseModel):
    """`{"on": true}` or `{"on": false}` and nothing else: a JSON boolean,
    never a string or a number read as one, and no other key."""

    model_config = ConfigDict(extra="forbid")

    on: StrictBool


async def _lock_setting(db: AsyncSession, gathering_id: UUID) -> Optional[datetime]:
    """THE GATHERING'S ROW LOCK, taken first by every writer that depends on
    the setting — the setting route, an emailed invitation's create and its
    accept on a group's gathering (api/invitations.py takes the same
    statement) — and the setting read under it, fresh; and, since CK-92.1,
    the places route (`put_place`), which reads nothing of the setting but
    writes the place rows an acceptance deletes, so the two take turns. Two of them on one
    gathering take turns: an acceptance a turn-off waited for is removed by
    it, and an acceptance or an invitation that waited for a turn-off finds
    the setting off. The lock is the gathering's alone, so the covers' order
    (the photograph, then the subject, then cover images) is untouched: none
    of these paths locks a photograph or a cover image."""
    return await db.scalar(
        select(Gathering.outside_invitations_since)
        .where(Gathering.id == gathering_id)
        .with_for_update()
    )


@router.put("/gatherings/{gathering_id}/outside-invitations")
async def put_outside_invitations(
    gathering_id: UUID,
    body: OutsideInvitationsIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Turn inviting people outside the group on or off (CK-92; the record
    §5, §6). `may_change_outside_invitations`; everyone else the gathering's
    404; a standalone gathering 409 `not_in_a_group`. ON stamps now and the
    caller's person; on again writes nothing. OFF, in ONE transaction:
    every invitation row an outsider holds (`from_outside`) is deleted, so
    they lose the gathering on every route at once; every LIVE pending
    invitation (neither consumed nor revoked, an expired one included) is
    revoked in the revoke route's shape, so its link answers `revoked`; and
    the setting is cleared. Off again writes nothing. Nothing else is
    touched: a member's row — a member who left the group included, read
    from the row and never from membership — their answers, an outsider's
    answers and photographs (still stored and charged), the places. Answers
    the detail body; `updated_at` is not stamped (who can see a gathering is
    not an edit of it)."""
    gathering = await _gathering_for_outside_setting(db, ctx, gathering_id)
    person_id = ctx.person.id
    since = await _lock_setting(db, gathering.id)
    now = datetime.now(timezone.utc)
    if body.on and since is None:
        await db.execute(
            update(Gathering)
            .where(Gathering.id == gathering.id)
            .values(outside_invitations_since=now, outside_invitations_by_person_id=person_id)
            .execution_options(synchronize_session=False)
        )
        # THE SETTING LINE (CK-102; the chat record §9): only on an actual
        # change, in this transaction and under this lock, into this
        # gathering's chat, its author the person who changed it. Drawn
        # only for the group's members (api/chat.py).
        db.add(setting_line(gathering.id, person_id, on=True))
    elif not body.on and since is not None:
        outsiders = await db.scalars(
            delete(GatheringInvitation)
            .where(
                GatheringInvitation.gathering_id == gathering.id,
                GatheringInvitation.from_outside.is_(True),
            )
            .returning(GatheringInvitation.person_id)
        )
        # The gathering's chat went with each of those rows, and so does what
        # its person kept in it.
        for outsider_id in outsiders.all():
            await end_chat_access(db, outsider_id, gathering.id)
        await db.execute(
            update(GatheringInvitationPending)
            .where(
                GatheringInvitationPending.gathering_id == gathering.id,
                GatheringInvitationPending.consumed_at.is_(None),
                GatheringInvitationPending.revoked_at.is_(None),
            )
            .values(
                revoked_at=now,
                expires_at=func.least(GatheringInvitationPending.expires_at, now),
            )
            .execution_options(synchronize_session=False)
        )
        await db.execute(
            update(Gathering)
            .where(Gathering.id == gathering.id)
            .values(outside_invitations_since=None, outside_invitations_by_person_id=None)
            .execution_options(synchronize_session=False)
        )
        db.add(setting_line(gathering.id, person_id, on=False))
    # Already as asked, nothing was written; either way the commit lets the
    # lock go — a commit, never a rollback, which would expire `ctx.person`
    # and the gathering this session holds (CK-77.1).
    await db.commit()
    # The caller's view of the gathering now: the invited tier reads it in
    # full, a group's admin or co-admin only shared with in the memory view.
    view = VIEW_FULL if await _in_invited_tier(db, gathering, ctx) else VIEW_MEMORY
    return await _detail_body(db, gathering, ctx, view)


@router.get("/gatherings/{gathering_id}/outside-invitations")
async def get_outside_invitations(
    gathering_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What turning it off would do (CK-92), for whoever may change it — the
    same audience and refusals as the PUT: whether it is on, since when and
    by whom, the outsiders who would lose the gathering — display names
    alone, in the order they accepted, then by row — and how many pending
    invitations still work and would stop: neither consumed nor revoked,
    and not yet expired (CK-92.1). The turn-off revokes the expired ones
    too, but an expired invitation already doesn't work, so it is not
    counted. No address, no person id, no
    invitation id: an organiser who may turn it off reads who it affects,
    and nothing more."""
    gathering = await _gathering_for_outside_setting(db, ctx, gathering_id)
    since, by_name = (
        await db.execute(
            select(Gathering.outside_invitations_since, Person.display_name)
            .select_from(Gathering)
            .outerjoin(Person, _opener_join())
            .where(Gathering.id == gathering.id)
        )
    ).one()
    outsiders = (
        await db.scalars(
            select(Person.display_name)
            .select_from(GatheringInvitation)
            .join(Person, Person.id == GatheringInvitation.person_id)
            .where(
                GatheringInvitation.gathering_id == gathering.id,
                GatheringInvitation.from_outside.is_(True),
            )
            .order_by(GatheringInvitation.created_at, GatheringInvitation.id)
        )
    ).all()
    pending = await db.scalar(
        select(func.count())
        .select_from(GatheringInvitationPending)
        .where(
            GatheringInvitationPending.gathering_id == gathering.id,
            GatheringInvitationPending.consumed_at.is_(None),
            GatheringInvitationPending.revoked_at.is_(None),
            GatheringInvitationPending.expires_at > datetime.now(timezone.utc),
        )
    )
    on = since is not None
    return {
        "on": on,
        "since": since.isoformat() if on else None,
        "by": by_name if on else None,
        "outsiders": [{"display_name": name} for name in outsiders],
        "pending": pending,
    }


@router.post("/gatherings/{gathering_id}/outside-alert/dismiss", status_code=204)
async def dismiss_outside_alert(
    gathering_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Dismiss the alert that this group's gathering invites people outside
    the group (CK-92; the record §5), for anyone the memory tier admits —
    everyone else the gathering's 404. The dismissal is a row per (gathering,
    person) whose `dismissed_at` moves to now on each press (an upsert on
    the key); it silences the alert until the setting is turned on again (a
    new stamp). With the setting off, or for a caller who is not a member of
    the group — an outsider, to whom the alert is never shown — nothing is
    written and the answer is still 204."""
    gathering, _view = await _gathering_for_memory(db, ctx, gathering_id)
    person_id = ctx.person.id
    if gathering.owning_group_id is None:
        return None
    on, in_group = (
        await db.execute(
            select(
                Gathering.outside_invitations_since.is_not(None),
                member_of(person_id, Gathering.owning_group_id),
            ).where(Gathering.id == gathering.id)
        )
    ).one()
    if not (on and in_group):
        return None
    now = datetime.now(timezone.utc)
    await db.execute(
        pg_insert(GatheringOutsideAlertDismissal)
        .values(gathering_id=gathering.id, person_id=person_id, dismissed_at=now)
        .on_conflict_do_update(
            index_elements=["gathering_id", "person_id"],
            set_={"dismissed_at": now},
        )
    )
    await db.commit()
    return None

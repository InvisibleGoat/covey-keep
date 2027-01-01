"""Phase 1 spine models (keeper spine since CK-12). Importing this package
registers every table on Base.metadata (alembic autogenerate depends on that)."""

from app.models.account import Account
from app.models.alert import AlertDevice, AlertEvent, AlertHold, AlertSettings, AlertSettled, ChatMute
from app.models.attendance import AttendanceRecord
from app.models.auth import (
    AccountDeletionRequest,
    AccountInvitation,
    EmailChangeRequest,
    MagicLinkToken,
    Session,
    TosAcceptance,
    WebauthnChallenge,
    WebauthnCredential,
)
from app.models.base import Base
from app.models.billing import BillingCustomer, Subscription
from app.models.capability import CapabilityProfile, Role, RoleLadder
from app.models.consent import ConsentRecord
from app.models.cover_image import CoverImage
from app.models.enums import (
    AccountKind,
    AlertKind,
    BillingPlan,
    BillingProvider,
    GatheringType,
    GroupType,
    InvitationChannel,
    JoinRequestOutcome,
    MediaFailureReason,
    MemberPlace,
    MediaLayer,
    MediaStatus,
    PublicationState,
    RSVPListVisibility,
    RSVPResponse,
)
from app.models.gathering import (
    Gathering,
    GatheringCoHost,
    GatheringInvitation,
    GatheringInvitationPending,
    GatheringMemberPlace,
    GatheringOutsideAlertDismissal,
    Occurrence,
)
from app.models.group import (
    Group,
    GroupCoAdmin,
    GroupInvitationPending,
    GroupJoinRequest,
    GroupLink,
    GroupLinkOpening,
    SubGroup,
)
from app.models.household import Household, Person
from app.models.items import ItemClaim, ItemSlot
from app.models.media import Media, MediaDerivative, MediaTag
from app.models.membership import Membership
from app.models.next_step import NextStepAcceptance, NextStepDismissal, NextStepTrigger
from app.models.organization import Organization
from app.models.post import ChatReadPosition, ChatTimeline, Post, PostReaction
from app.models.rsvp import RSVP, RSVPCompanion

__all__ = [
    "Account",
    "AccountKind",
    "AlertDevice",
    "AlertEvent",
    "AlertHold",
    "AlertKind",
    "AlertSettings",
    "AlertSettled",
    "AttendanceRecord",
    "Base",
    "BillingCustomer",
    "BillingPlan",
    "BillingProvider",
    "CapabilityProfile",
    "ChatMute",
    "ChatReadPosition",
    "ChatTimeline",
    "ConsentRecord",
    "CoverImage",
    "AccountDeletionRequest",
    "AccountInvitation",
    "EmailChangeRequest",
    "Gathering",
    "GatheringCoHost",
    "GatheringInvitation",
    "GatheringInvitationPending",
    "GatheringMemberPlace",
    "GatheringOutsideAlertDismissal",
    "GatheringType",
    "Group",
    "GroupCoAdmin",
    "GroupInvitationPending",
    "GroupJoinRequest",
    "GroupLink",
    "GroupLinkOpening",
    "GroupType",
    "Household",
    "InvitationChannel",
    "ItemClaim",
    "JoinRequestOutcome",
    "ItemSlot",
    "MagicLinkToken",
    "Media",
    "MediaDerivative",
    "MediaFailureReason",
    "MediaLayer",
    "MediaStatus",
    "MediaTag",
    "MemberPlace",
    "Membership",
    "NextStepAcceptance",
    "NextStepDismissal",
    "NextStepTrigger",
    "Occurrence",
    "Organization",
    "Person",
    "Post",
    "PostReaction",
    "PublicationState",
    "RSVP",
    "RSVPCompanion",
    "RSVPListVisibility",
    "RSVPResponse",
    "Role",
    "RoleLadder",
    "Session",
    "SubGroup",
    "Subscription",
    "TosAcceptance",
    "WebauthnChallenge",
    "WebauthnCredential",
]

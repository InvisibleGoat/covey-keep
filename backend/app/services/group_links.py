"""Whether a group's link is live — ONE test, two routers (CK-111; THE DESIGN
B.7). Lifted from `api/group_links.py::_resolve_link_token` unchanged.

Live means what the link's own routes have always meant: the token's MAC
checks under the session secret (`security.parse_group_link_token`), its row
exists, it is not revoked and it has not run out. The link's preview and
join (`api/group_links.py`) and sign-up through the link (`api/auth.py`,
at request-link from the token and at verify from the link's id on the
sign-in record) all read it here, so the ways in cannot drift apart.

WHY HERE, AND NOT IN THE ROUTER IT CAME FROM: `api/group_links.py` imports
`api/auth.py` (for RATE_WINDOW), so auth importing the router back is a
cycle; a service both routers import is the shape every other shared rule
has (services/groups.py, services/covers.py). It reads the models, the
settings and app/security.py, and nothing in the API layer.

The token is a bearer credential: it is never stored, and NOTHING HERE MAY
LOG — no logger is named in this module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import GroupLink
from app.security import parse_group_link_token

VALID = "valid"


def link_status(row: Optional[GroupLink], now: datetime) -> str:
    """A link row's status: `invalid` (no row), `revoked`, `expired` or
    `valid`. Revoked outranks expired — a replaced link has BOTH stamps'
    semantics (revoked_at set, expires_at forced), and "withdrawn or
    replaced" is the truthful message for it."""
    if row is None:
        return "invalid"
    if row.revoked_at is not None:
        return "revoked"
    if row.expires_at <= now:
        return "expired"
    return VALID


async def resolve_link_token(
    db: AsyncSession, token: str, now: datetime
) -> tuple[str, Optional[GroupLink]]:
    """Resolve a raw link token to (status, row). Statuses: valid, expired,
    revoked, invalid. An unknown id and a wrong MAC are the same `invalid`."""
    link_id = parse_group_link_token(token, settings.session_secret)
    if link_id is None:
        return "invalid", None
    row = await db.get(GroupLink, link_id)
    return link_status(row, now), row

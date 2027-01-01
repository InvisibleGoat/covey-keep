"""Which terms are current, and whether a person has accepted them (CK-112; its
own module since CK-119, because the worker asks it too: someone whose terms
are waiting is sent no alert). The gate itself, and the two dependencies that
apply it, are api/deps.py's, which imports both names from here.

The models and SQLAlchemy only; no logger."""

from sqlalchemy import func, select

from app.models import Person, TosAcceptance

# The terms the sign-in form presents today, and that every account must have
# accepted to use anything behind a session (CK-112). 1 = the CK-26 private
# test notice; 2 = the notice as revised at CK-73.3; 3 = version 2 with
# CK-83b's paragraph on covers; 4 = version 3 with CK-100's photos and email
# paragraphs; 5 = version 4 with CK-102's paragraph on the chat; 6 = version 5
# with CK-104's sentences on reactions, how far a person has read and typing;
# 7 = the published Terms of Service and Privacy Policy (CK-112); 8 = version
# 7 with the photo backup and the database's backups (CK-114); 9 = version 8
# with the 6-digit sign-in code (CK-115); 10 = version 9 with a group's past
# messages, which its admin can open to every member (CK-116); 11 = version 10
# with alerts (CK-119); 12 = version 11 with a group's description, and its
# picture and description shown to someone invited (CK-119.2). The sign-in validator keeps accepting every version from 1 up to this one: a browser
# still on an old bundle showed its user that version's text, and the number
# it sends is then the TRUE record of what they agreed to. Never renumber an
# existing version, and never narrow the lower bound
# (decisions/2026-08-31-private-alpha-scope.md §3, §3.1).
TOS_VERSION = 12


def newest_acceptance():
    """The person's newest accepted version, as a scalar subquery correlated
    to `Person` — read in the statement that loads the person, so the gate
    adds no statement to any request (CK-112)."""
    return (
        select(func.max(TosAcceptance.version))
        .where(TosAcceptance.person_id == Person.id)
        .correlate(Person)
        .scalar_subquery()
    )

"""Which Sales deal a meeting was about, from its attendees' emails (shared by the Fireflies and Google Calendar syncs).

A meeting matches a deal by an attendee's email among the deal's contacts (exact: accepted as evidence), else by the
company domain of an attendee's email (weak: offered for review, never accepted on its own; never personal domains
like gmail.com, never the member's own company). Attendees from the member's own company are ignored. When several
deals match, open deals win over archived ones; a meeting that still matches several deals is offered to each for a
person to choose (`sales_evidence.offer`), and one that matches none is not recorded.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from sqlalchemy.orm import Session


def domain(email: str) -> str:
    return email.rsplit("@", 1)[-1]


def own_domain(user_email: str) -> str:
    """The member's company domain ("" when their email is unknown)."""
    return domain((user_email or "").lower()) if "@" in (user_email or "") else ""


class DealMatcher:
    """The workspace's deal contacts, indexed once per sync run."""

    def __init__(self, db: Session, user_email: str) -> None:
        from app.email_domains import PERSONAL
        from app.models import SalesContact, SalesDeal

        self.own = own_domain(user_email)
        self.by_email: dict[str, set[int]] = {}
        self.by_domain: dict[str, set[int]] = {}
        self.active = {d for (d,) in db.query(SalesDeal.id).filter(SalesDeal.archived.is_(False)).all()}
        for deal_id, email in db.query(SalesContact.deal_id, SalesContact.email).filter(SalesContact.email != "").all():
            email = email.lower()
            self.by_email.setdefault(email, set()).add(deal_id)
            contact_domain = domain(email)
            if contact_domain not in PERSONAL and contact_domain != self.own:
                self.by_domain.setdefault(contact_domain, set()).add(deal_id)

    def outside(self, emails: Iterable[str]) -> set[str]:
        """The attendees from outside the member's own company."""
        return {e for e in emails if domain(e) != self.own}

    def match(self, emails: Iterable[str]) -> tuple[set[int], str]:
        """(deals, how): how = "contact_email" when an attendee is a contact of those deals, "company_domain" when
        only their company's domain points there. No outside attendee or no deal: (set(), "")."""
        outside = self.outside(emails)
        if not outside:
            return set(), ""
        found, how = set().union(*(self.by_email.get(e, set()) for e in outside)), "contact_email"
        if not found:
            found, how = set().union(*(self.by_domain.get(domain(e), set()) for e in outside)), "company_domain"
        if len(found) > 1:
            found = found & self.active or found  # prefer the open deal over archived ones
        return found, (how if found else "")

    def deals(self, emails: Iterable[str]) -> set[int]:
        """The deals these attendees point to (any rule)."""
        return self.match(emails)[0]


def linkedin_profile(value: str) -> str:
    """A person's LinkedIn profile link, or "" when empty. Raises ValueError for anything else: only https, a
    linkedin.com host (or a subdomain such as a country one), an /in/<name> profile path, no user or password."""
    from urllib.parse import urlsplit

    value = (value or "").strip()
    if not value:
        return ""
    parts = urlsplit(value)
    host = (parts.hostname or "").lower()
    if (parts.scheme != "https" or parts.username or parts.password or parts.port
            or not (host == "linkedin.com" or host.endswith(".linkedin.com"))
            or not re.match(r"^/in/[^/]+/?$", parts.path or "")):
        raise ValueError("Use a LinkedIn profile link, like https://www.linkedin.com/in/name")
    return value[:500]

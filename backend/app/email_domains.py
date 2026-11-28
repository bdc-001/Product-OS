"""Which email addresses may create a workspace (AC-4621): company emails only.

- Personal (free) mail providers and throwaway (disposable) inboxes cannot sign up or create a workspace.
  The built-in lists are below; internal staff add more domains in the internal console (Sign-up rules),
  stored in `platform_settings` (key `blocked_email_domains`), so no deploy is needed.
- A subdomain is blocked with its parent: `mail.yahoo.com` counts as `yahoo.com`.
- Blocking is only about creating workspaces. A blocked address may still be invited: the owner or an
  admin chose that person, and the invitation link proves the inbox. Such a person may use a password
  (AC-4621 follow-up) or Google / Microsoft.

Each process caches the extra domains for CACHE_SECONDS; a change in the console reaches every process
within that time (at once in the process that saved it).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

SETTING_KEY = "blocked_email_domains"
CACHE_SECONDS = 60
MAX_EXTRA = 500

# Free mail providers (the common free providers first).
PERSONAL = frozenset("""
gmail.com googlemail.com outlook.com hotmail.com live.com msn.com hotmail.co.uk hotmail.fr outlook.in yahoo.com
yahoo.co.in yahoo.co.uk yahoo.fr ymail.com rocketmail.com icloud.com me.com mac.com aol.com zoho.com zohomail.com
protonmail.com proton.me pm.me mail.com gmx.com gmx.net yandex.com yandex.ru rediffmail.com tutanota.com fastmail.com
inbox.com mail.ru
outlook.co.uk outlook.de outlook.fr live.co.uk live.in hotmail.de hotmail.it yahoo.de yahoo.it yahoo.es yahoo.com.br
yahoo.co.jp aol.co.uk gmx.de web.de t-online.de freenet.de libero.it virgilio.it laposte.net orange.fr free.fr sfr.fr
wanadoo.fr seznam.cz wp.pl o2.pl interia.pl qq.com 163.com 126.com sina.com naver.com hanmail.net daum.net
tutanota.de tuta.io tuta.com protonmail.ch hey.com duck.com mailfence.com rediff.com yandex.ua ukr.net bk.ru list.ru
inbox.ru rambler.ru
""".split())

# Throwaway inboxes: anyone can read them, so they prove nothing about a company.
DISPOSABLE = frozenset("""
mailinator.com mailinator.net mailinator2.com guerrillamail.com guerrillamail.net guerrillamail.org guerrillamailblock.com
sharklasers.com grr.la spam4.me 10minutemail.com 10minutemail.net temp-mail.org temp-mail.io tempmail.com tempmail.net
tempmailo.com tempail.com tempr.email yopmail.com yopmail.net yopmail.fr trashmail.com trashmail.de trashmail.net
getnada.com nada.email maildrop.cc dispostable.com throwawaymail.com mohmal.com emailondeck.com fakeinbox.com
mintemail.com mailnesia.com spamgourmet.com burnermail.io moakt.com mail.tm mailpoof.com mytemp.email
emailfake.com fakemail.net discard.email mailcatch.com inboxkitten.com getairmail.com dropmail.me 33mail.com
spambox.us mailsac.com harakirimail.com tempinbox.com jetable.org
""".split())

BUILT_IN = PERSONAL | DISPOSABLE

_lock = threading.Lock()
_cache: tuple[float, frozenset[str]] | None = None


def domain_of(email: str) -> str:
    return (email or "").strip().lower().rpartition("@")[2].strip(".")


def _with_parents(domain: str):
    """`a.b.example.com` -> itself, `b.example.com`, `example.com` (never a bare `com`)."""
    labels = domain.split(".")
    for index in range(len(labels) - 1):
        yield ".".join(labels[index:])


def _load_extra() -> frozenset[str]:
    from app import context
    from app.database import SessionLocal
    from app.models import PlatformSetting

    db = SessionLocal()
    try:
        with context.system():
            row = db.get(PlatformSetting, SETTING_KEY)
            values = row.value if row is not None and isinstance(row.value, list) else []
            return frozenset(str(value).strip().lower() for value in values if str(value).strip())
    finally:
        db.close()


def extra_blocked() -> frozenset[str]:
    """The domains internal staff added (cached briefly). If the database cannot be read, the last known
    list is kept, or none: the built-in lists still apply."""
    global _cache
    with _lock:
        if _cache is not None and time.monotonic() - _cache[0] < CACHE_SECONDS:
            return _cache[1]
    try:
        values = _load_extra()
    except Exception:
        log.exception("blocked email domains could not be read; using the built-in lists")
        with _lock:
            return _cache[1] if _cache is not None else frozenset()
    with _lock:
        _cache = (time.monotonic(), values)
    return values


def forget() -> None:
    global _cache
    with _lock:
        _cache = None


def blocked_domain(email: str) -> str:
    """The blocked domain that matches `email` (itself or a parent domain), or ""."""
    domain = domain_of(email)
    if not domain:
        return ""
    extra = None
    for candidate in _with_parents(domain):
        if candidate in BUILT_IN:
            return candidate
        if extra is None:
            extra = extra_blocked()
        if candidate in extra:
            return candidate
    return ""


def is_blocked(email: str) -> bool:
    """True for personal and throwaway addresses: they cannot sign up or create a workspace."""
    return bool(blocked_domain(email))


def save_extra(db: Session, domains: list[str], user_id: int | None) -> list[str]:
    """Replace the extra blocked domains (already cleaned). The caller commits."""
    from app.models import PlatformSetting

    row = db.get(PlatformSetting, SETTING_KEY)
    if row is None:
        row = PlatformSetting(key=SETTING_KEY)
    row.value = list(domains)
    row.updated_at = datetime.utcnow()
    row.updated_by_user_id = user_id
    db.add(row)
    return list(domains)


def saved_extra(db: Session) -> tuple[list[str], datetime | None]:
    from app.models import PlatformSetting

    row = db.get(PlatformSetting, SETTING_KEY)
    if row is None or not isinstance(row.value, list):
        return [], None
    return [str(value) for value in row.value], row.updated_at

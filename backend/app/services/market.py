"""The workspace's market (Settings → Product profile → Market): the country it sells in, its languages, currency,
phone code and the personal ID document people there know. Films, examples, number formats and screenshots use it,
so nothing in code assumes one country.

A workspace sets only the country; the other values come from the country table below unless the workspace types
its own. Without a country everything stays neutral (English, no phone code, a generic ID). The table is general
reference data about countries (like a calendar), not any customer's content.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

# code: (name, calling code, currency, personal ID document, default languages main first)
COUNTRIES: dict[str, tuple[str, str, str, str, tuple[str, ...]]] = {
    "AE": ("United Arab Emirates", "+971", "AED", "Emirates ID", ("en", "ar")),
    "AR": ("Argentina", "+54", "ARS", "DNI", ("es",)),
    "AU": ("Australia", "+61", "AUD", "Tax File Number", ("en",)),
    "BR": ("Brazil", "+55", "BRL", "CPF", ("pt",)),
    "CA": ("Canada", "+1", "CAD", "Social Insurance Number", ("en", "fr")),
    "CN": ("China", "+86", "CNY", "Resident ID card number", ("zh",)),
    "DE": ("Germany", "+49", "EUR", "Tax ID (Steuer-ID)", ("de",)),
    "EG": ("Egypt", "+20", "EGP", "National ID number", ("ar",)),
    "ES": ("Spain", "+34", "EUR", "DNI", ("es",)),
    "FR": ("France", "+33", "EUR", "Social security number", ("fr",)),
    "GB": ("United Kingdom", "+44", "GBP", "National Insurance number", ("en",)),
    "HK": ("Hong Kong", "+852", "HKD", "HKID number", ("en", "zh")),
    "ID": ("Indonesia", "+62", "IDR", "NIK (KTP)", ("id",)),
    "IE": ("Ireland", "+353", "EUR", "PPS number", ("en",)),
    "IN": ("India", "+91", "INR", "PAN card", ("en", "hi")),
    "IT": ("Italy", "+39", "EUR", "Codice fiscale", ("it",)),
    "JP": ("Japan", "+81", "JPY", "My Number", ("ja",)),
    "KE": ("Kenya", "+254", "KES", "National ID number", ("en", "sw")),
    "KR": ("South Korea", "+82", "KRW", "Resident registration number", ("ko",)),
    "MX": ("Mexico", "+52", "MXN", "CURP", ("es",)),
    "MY": ("Malaysia", "+60", "MYR", "MyKad number", ("en", "ms")),
    "NG": ("Nigeria", "+234", "NGN", "NIN", ("en",)),
    "NL": ("Netherlands", "+31", "EUR", "BSN", ("nl",)),
    "NZ": ("New Zealand", "+64", "NZD", "IRD number", ("en",)),
    "PH": ("Philippines", "+63", "PHP", "PhilSys ID", ("en", "tl")),
    "PL": ("Poland", "+48", "PLN", "PESEL", ("pl",)),
    "SA": ("Saudi Arabia", "+966", "SAR", "National ID number", ("ar", "en")),
    "SE": ("Sweden", "+46", "SEK", "Personnummer", ("sv",)),
    "SG": ("Singapore", "+65", "SGD", "NRIC number", ("en",)),
    "TH": ("Thailand", "+66", "THB", "Thai ID card number", ("th",)),
    "TR": ("Turkey", "+90", "TRY", "T.C. Kimlik No", ("tr",)),
    "US": ("United States", "+1", "USD", "Social Security number", ("en",)),
    "VN": ("Vietnam", "+84", "VND", "Citizen ID card number", ("vi",)),
    "ZA": ("South Africa", "+27", "ZAR", "ID number", ("en",)),
}
NEUTRAL_ID = "national ID number"
MAX_LANGUAGES = 6
LANGUAGE_RE = re.compile(r"^[a-z]{2,3}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
PHONE_RE = re.compile(r"^\+\d{1,4}$")


class MarketRejected(ValueError):
    """The market cannot be saved; the message says why."""


@dataclass
class Market:
    country: str = ""
    country_name: str = ""
    languages: list[str] = field(default_factory=lambda: ["en"])
    currency: str = ""
    phone_code: str = ""
    id_document: str = NEUTRAL_ID

    @property
    def main_language(self) -> str:
        return self.languages[0] if self.languages else "en"

    @property
    def locale(self) -> str:
        """BCP 47 for dates, numbers and voices: `en-IN`, `de-DE`; `en-US` without a country."""
        return f"{self.main_language}-{self.country}" if self.country else "en-US"

    def film_props(self) -> dict:
        """What a film render needs (Remotion `market` prop)."""
        return {"country": self.country, "locale": self.locale, "phoneCode": self.phone_code,
                "idDocument": self.id_document, "languages": list(self.languages)}

    def prompt_facts(self) -> dict:
        """What the writers are told about the market (they write examples and names that fit it)."""
        return {"country": self.country_name or "not set (keep names, places and formats international)",
                "languages": list(self.languages), "currency": self.currency or "none (avoid money amounts)",
                "phone_code": self.phone_code or "none (show only masked digits, no country code)",
                "personal_id_document": self.id_document}


def clean(values: dict) -> dict:
    """The stored overrides, checked: an empty value means "the country's default"."""
    country = str(values.get("country") or "").strip().upper()
    if country and country not in COUNTRIES:
        raise MarketRejected("Choose a country from the list.")
    languages = [str(code).strip().lower() for code in values.get("languages") or [] if str(code).strip()]
    languages = list(dict.fromkeys(languages))
    if len(languages) > MAX_LANGUAGES or any(not LANGUAGE_RE.match(code) for code in languages):
        raise MarketRejected(f"Choose up to {MAX_LANGUAGES} languages from the list.")
    currency = str(values.get("currency") or "").strip().upper()
    if currency and not CURRENCY_RE.match(currency):
        raise MarketRejected("Write the currency as its 3-letter code, e.g. EUR.")
    phone = str(values.get("phone_code") or "").strip().replace(" ", "")
    if phone and not PHONE_RE.match(phone):
        raise MarketRejected("Write the phone code like +44.")
    id_document = " ".join(str(values.get("id_document") or "").split())[:60]
    return {"country": country, "languages": languages, "currency": currency, "phone_code": phone, "id_document": id_document}


def resolve(stored: dict) -> Market:
    """The market in use: the workspace's own values, else its country's."""
    country = str(stored.get("country") or "").upper()
    base = COUNTRIES.get(country)
    if base is None:
        return Market(languages=list(stored.get("languages") or ["en"]), currency=stored.get("currency") or "",
                      phone_code=stored.get("phone_code") or "", id_document=stored.get("id_document") or NEUTRAL_ID)
    name, calling, currency, id_document, languages = base
    return Market(country=country, country_name=name, languages=list(stored.get("languages") or languages),
                  currency=stored.get("currency") or currency, phone_code=stored.get("phone_code") or calling,
                  id_document=stored.get("id_document") or id_document)


def stored_values(ws) -> dict:
    return {"country": ws.market_country or "", "languages": list(ws.market_languages or []), "currency": ws.market_currency or "",
            "phone_code": ws.market_phone_code or "", "id_document": ws.market_id_document or ""}


def current(db=None) -> Market:
    """The active workspace's market; neutral without a workspace."""
    from app import context
    from app.connections import store

    if context.current() is None:
        return Market()
    own = db is None
    if own:
        from app.database import SessionLocal

        db = SessionLocal()
    try:
        return resolve(stored_values(store.workspace_row(db)))
    except Exception:
        log.exception("the workspace market could not be read")
        return Market()
    finally:
        if own:
            db.close()


def country_from_locale(value: str) -> str:
    """`en-IN` → IN (a browser's language tag at sign-up); "" when it names no known country."""
    match = re.search(r"[-_]([A-Za-z]{2})\b", str(value or ""))
    code = match.group(1).upper() if match else ""
    return code if code in COUNTRIES else ""


def countries_out() -> list[dict]:
    return [{"code": code, "name": name, "phone_code": calling, "currency": currency, "id_document": id_document,
             "languages": list(languages)} for code, (name, calling, currency, id_document, languages) in sorted(COUNTRIES.items(), key=lambda kv: kv[1][0])]

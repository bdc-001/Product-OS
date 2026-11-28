"""AC-4640: no runtime code names a customer company, its products, people or rivals, one country's details or one
brand's colours. A customer's own content lives in its workspace; runtime code is the same for every workspace.

Which names and colours to refuse is private to whoever runs the check: list them in `tests/local/forbidden.json`
(never committed; `.gitignore`), e.g. `{"names": ["Acme", "AcmeCloud"], "colours": ["1A62F2"]}`, or in the
FORBIDDEN_NAMES / FORBIDDEN_COLOURS environment variables (comma-separated). Without a list those two checks skip.
"""

import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = [ROOT / "backend" / "app", ROOT / "frontend" / "app", ROOT / "frontend" / "lib", ROOT / "render" / "remotion" / "src",
           ROOT / "render" / "remotion" / "scripts"]
SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".css"}
LOCAL = Path(__file__).resolve().parent / "local" / "forbidden.json"


def _forbidden(key: str) -> list[str]:
    values = json.loads(LOCAL.read_text(encoding="utf-8")).get(key) or [] if LOCAL.is_file() else []
    values += [v for v in os.environ.get(f"FORBIDDEN_{key.upper()}", "").split(",")]
    return [v.strip() for v in values if str(v).strip()]


# One country's details (AC-4640 K5): its time zone, locale, ID documents, phone code, currency and language words.
# A workspace's market (services/market.py) holds them; runtime code reads the market, never one country.
COUNTRY = re.compile(r"Asia/Kolkata|Asia/Calcutta|\ben-IN\b|\bIST\b|\bPAN card\b|Aadhaar|\+91\b|\bINR\b|\blakh|\bcrore|₹"
                     r"|\bHaan\b|\bHinglish\b|\bIndic\b|\bIndian\b")
COUNTRY_ALLOWED = {
    "backend/app/services/market.py": "the country reference table (every country's code, currency and ID document)",
    "backend/app/services/competitive.py": "₹ is one of the currency signs that mark a news sentence as a fact",
    "frontend/app/workspace-switcher.tsx": "a list of time zones to choose from",
    "frontend/app/workspace/[workspace]/settings/page.tsx": "a list of time zones to choose from",
    "frontend/lib/workspace-time.ts": "examples of zone labels in a comment",
    "frontend/lib/sales.ts": "examples of number grouping in a comment",
    "frontend/lib/platform.ts": "examples of locales in a comment",
    "backend/app/workspaces.py": "examples of locales in a comment",
}


def _files():
    for base in RUNTIME:
        for path in base.rglob("*"):
            if path.is_file() and path.suffix in SUFFIXES and "node_modules" not in path.parts:
                yield path


def test_no_runtime_code_names_a_customer_company():
    names = _forbidden("names")
    if not names:
        pytest.skip("no forbidden names listed (tests/local/forbidden.json or FORBIDDEN_NAMES)")
    pattern = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b")  # case-sensitive: list each spelling
    found = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if pattern.search(line):
                found.append(f"{rel}:{number}: {line.strip()[:120]}")
    assert found == [], "Company-specific text in runtime code (move it into the workspace's data):\n" + "\n".join(found)


def test_no_runtime_code_assumes_one_country():
    found = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in COUNTRY_ALLOWED:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if COUNTRY.search(line):
                found.append(f"{rel}:{number}: {line.strip()[:120]}")
    assert found == [], "Country-specific text in runtime code (read the workspace market instead):\n" + "\n".join(found)


def test_every_country_exception_still_needs_its_reason():
    for rel in COUNTRY_ALLOWED:
        assert COUNTRY.search((ROOT / rel).read_text(encoding="utf-8")), f"{rel} no longer names a country detail: drop it"


# One brand's colours. Colours come from the workspace's Design system: backend code reads collateral_design /
# gdocs_style.docs_theme, pages use var(--...), films map their drawn palette with brandTone().
PALETTE_ALLOWED = {
    "render/remotion/src/marketing/palette.ts": "the films' drawn base palette, remapped onto the workspace's colours",
    "backend/app/static/artifacts/brief.css": ":root defaults, always replaced by the Design system tokens (collateral_design.css)",
    "backend/app/static/artifacts/deck.css": ":root defaults, always replaced by the Design system tokens (collateral_design.css)",
}


def test_no_runtime_code_uses_one_brands_palette():
    colours = [c.lstrip("#") for c in _forbidden("colours")]
    if not colours:
        pytest.skip("no forbidden colours listed (tests/local/forbidden.json or FORBIDDEN_COLOURS)")
    pattern = re.compile(r'(?<!brandTone\(")(?<!brandTone\("#)#?\b(?:' + "|".join(re.escape(c) for c in colours) + r")\b", re.I)
    found = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in PALETTE_ALLOWED:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if pattern.search(line):
                found.append(f"{rel}:{number}: {line.strip()[:120]}")
    assert found == [], "A fixed brand colour in runtime code (use the workspace's Design system):\n" + "\n".join(found)

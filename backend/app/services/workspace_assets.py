"""Copy a workspace's own brand content from a folder into that workspace, fill-only (AC-4640).

Used by the one-time migration that moved a company's content out of code, and by `seed-workspace` for a seed that
names an assets folder (`ASSETS`). The folder belongs to that one workspace's seed; runtime code never reads it.

Folder layout (every part optional):
    logos/<logo-dark|logo-light|mark|wordmark>.<svg|png|jpg>
    references/brief/*.<png|jpg|jpeg|webp>      example pages (kept in name order)
    guides/<one of brand.GUIDE_FILES>           the workspace's own design / film guides and stylesheets
    exemplars.json                              its own example content for the writers
    design-system.json                          its design system (saved only when it has none)
    pronunciation.json                          its pronunciation list {id, items}
    market-watch.json                           its Market watch: topics, ambiguous_names, news_terms, news_region,
                                                and starting competitors, capabilities and watches
    voices.json                                 its Brand voices {provider, voices: [{role, voice_id, name, ...}]}

Fill-only: a logo, a kind of reference, or a profile value the workspace already has is never replaced. Works on
a plain SQLAlchemy connection (raw SQL), so the migration and the seed tool behave the same.
"""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

LOGO_STEMS = ("logo-dark", "logo-light", "mark", "wordmark")
LOGO_EXTS = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
IMAGE_EXTS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
REFERENCE_FOLDERS = {"reference-brief": "brief"}  # films take no references


def _load(raw) -> dict:
    if isinstance(raw, dict):
        return dict(raw)
    try:
        return json.loads(raw or "{}") or {}
    except (TypeError, ValueError):
        return {}


def _load_list(raw) -> list:
    if isinstance(raw, list):
        return raw
    try:
        value = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _json_param(conn) -> str:
    return "CAST(:value AS jsonb)" if conn.dialect.name == "postgresql" else ":value"


def _row(conn, workspace_id: int, kind: str, name: str, path: str, size: int, mime: str, position: int) -> None:
    conn.execute(text("INSERT INTO brand_files (workspace_id, kind, name, path, size, mime, position, uploaded_at) "
                      "VALUES (:ws, :kind, :name, :path, :size, :mime, :position, :at)"),
                 {"ws": workspace_id, "kind": kind, "name": name[:200], "path": path, "size": size, "mime": mime,
                  "position": position, "at": datetime.utcnow()})


def register_uploaded_logos(conn, workspace_id: int, workspace_dir: Path) -> list[str]:
    """Track logos already uploaded into `brand/` (before brand_files existed)."""
    done = []
    for stem in LOGO_STEMS:
        if conn.execute(text("SELECT 1 FROM brand_files WHERE workspace_id = :ws AND kind = :kind"), {"ws": workspace_id, "kind": stem}).first():
            continue
        for ext, mime in LOGO_EXTS.items():
            path = workspace_dir / "brand" / f"{stem}{ext}"
            if path.is_file():
                _row(conn, workspace_id, stem, path.name, f"brand/{path.name}", path.stat().st_size, mime, 0)
                done.append(f"logo {stem}")
                break
    return done


def apply_assets(conn, workspace_id: int, folder: Path, workspace_dir: Path) -> list[str]:
    """Copy what the workspace does not have yet from `folder`. Returns what changed, by name only."""
    return (apply_brand(conn, workspace_id, folder, workspace_dir) + apply_market(conn, workspace_id, folder)
            + apply_voices(conn, workspace_id, folder))


def apply_voices(conn, workspace_id: int, folder: Path) -> list[str]:
    """The Brand voices part of `folder` (`voices.json`), fill-only: a voice the library already has (same provider
    and id) is skipped, and a role is pinned only when no voice holds it yet."""
    source = folder / "voices.json"
    if not source.is_file():
        return []
    data = json.loads(source.read_text(encoding="utf-8"))
    provider = str(data.get("provider") or "cartesia")
    have = {(p, v) for p, v in conn.execute(text("SELECT provider, voice_id FROM brand_voices WHERE workspace_id = :ws"), {"ws": workspace_id})}
    roles = {r for (r,) in conn.execute(text("SELECT role FROM brand_voices WHERE workspace_id = :ws AND role <> ''"), {"ws": workspace_id})}
    position = conn.execute(text("SELECT COALESCE(MAX(position), 0) FROM brand_voices WHERE workspace_id = :ws"), {"ws": workspace_id}).scalar() or 0
    now = datetime.utcnow()
    added = []
    for voice in data.get("voices") or []:
        voice_id = str(voice.get("voice_id") or "")[:120]
        if not voice_id or (provider, voice_id) in have:
            continue
        role = str(voice.get("role") or "")
        role = role if role and role not in roles else ""
        position += 1
        conn.execute(text("INSERT INTO brand_voices (workspace_id, provider, voice_id, name, description, language, speed, emotion, role, position, created_at, updated_at) "
                          "VALUES (:ws, :provider, :voice_id, :name, :description, :language, :speed, :emotion, :role, :position, :at, :at)"),
                     {"ws": workspace_id, "provider": provider, "voice_id": voice_id, "name": str(voice.get("name") or "Voice")[:60],
                      "description": str(voice.get("description") or "")[:300], "language": str(voice.get("language") or "en")[:16],
                      "speed": float(voice.get("speed") or 1.0), "emotion": str(voice.get("emotion") or ""), "role": role,
                      "position": position, "at": now})
        roles.add(role)
        have.add((provider, voice_id))
        added.append(voice["name"])
    return [f"brand voices ({len(added)})"] if added else []


def apply_brand(conn, workspace_id: int, folder: Path, workspace_dir: Path, *, drop_pack: bool = True) -> list[str]:
    """The brand part of `folder`: logos, example pages, guides, example content, design system
    and pronunciation list."""
    from app.services.brand import GUIDE_FILES

    done: list[str] = []
    if not folder.is_dir():
        return done
    brand_dir = workspace_dir / "brand"

    for stem in LOGO_STEMS:
        if any((brand_dir / f"{stem}{ext}").is_file() for ext in LOGO_EXTS):
            continue
        for ext, mime in LOGO_EXTS.items():
            source = folder / "logos" / f"{stem}{ext}"
            if source.is_file():
                brand_dir.mkdir(parents=True, exist_ok=True)
                target = brand_dir / f"{stem}{ext}"
                shutil.copyfile(source, target)
                conn.execute(text("DELETE FROM brand_files WHERE workspace_id = :ws AND kind = :kind"), {"ws": workspace_id, "kind": stem})
                _row(conn, workspace_id, stem, source.name, f"brand/{target.name}", target.stat().st_size, mime, 0)
                done.append(f"logo {stem}")
                break

    for kind, sub in REFERENCE_FOLDERS.items():
        sources = sorted(p for p in (folder / "references" / sub).glob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS) \
            if (folder / "references" / sub).is_dir() else []
        has = conn.execute(text("SELECT 1 FROM brand_files WHERE workspace_id = :ws AND kind = :kind"), {"ws": workspace_id, "kind": kind}).first()
        if not sources or has:
            continue
        target_dir = brand_dir / "references" / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        for position, source in enumerate(sources[:6], start=1):
            target = target_dir / f"{uuid.uuid4().hex}{source.suffix.lower()}"
            shutil.copyfile(source, target)
            _row(conn, workspace_id, kind, source.name, f"brand/references/{sub}/{target.name}", target.stat().st_size,
                 IMAGE_EXTS[source.suffix.lower()], position)
        done.append(f"{kind} ({min(len(sources), 6)})")

    raw = conn.execute(text("SELECT profile FROM workspaces WHERE id = :ws"), {"ws": workspace_id}).scalar()
    profile = _load(raw)
    changed = False
    guides = dict(profile.get("collateral_guides") or {})
    for name in GUIDE_FILES:
        source = folder / "guides" / name
        if source.is_file() and not str(guides.get(name) or "").strip():
            guides[name] = source.read_text(encoding="utf-8")
            done.append(f"guide {name}")
    if guides != (profile.get("collateral_guides") or {}):
        profile["collateral_guides"], changed = guides, True
    for key, file_name in (("collateral_exemplars", "exemplars.json"), ("pronunciation", "pronunciation.json")):
        source = folder / file_name
        if source.is_file() and not profile.get(key):
            profile[key], changed = json.loads(source.read_text(encoding="utf-8")), True
            done.append(key)
    source = folder / "design-system.json"
    if source.is_file() and not (profile.get("collateral_design") or {}).get("system"):
        profile["collateral_design"] = {"system": json.loads(source.read_text(encoding="utf-8")), "source": "custom"}
        changed = True
        done.append("collateral_design")
    brand = dict(profile.get("brand") or {})
    if drop_pack and "pack" in brand:  # the old per-company switch: content now lives in the workspace itself
        brand.pop("pack")
        profile["brand"], changed = brand, True
    if changed:
        _save_profile(conn, workspace_id, profile)
    return done


def _save_profile(conn, workspace_id: int, profile: dict) -> None:
    conn.execute(text(f"UPDATE workspaces SET profile = {_json_param(conn)}, config_version = COALESCE(config_version, 0) + 1 "
                      "WHERE id = :ws"), {"value": json.dumps(profile), "ws": workspace_id})


def apply_market(conn, workspace_id: int, folder: Path) -> list[str]:
    """The Market watch part of `folder` (`market-watch.json`), fill-only: topics only when the workspace has none;
    each news setting only when empty; competitors, capabilities and watches it does not have yet (by slug, name
    and URL; ones the team removed or paused are left as they are)."""
    from sqlalchemy import inspect

    from app.services.news_relevance import clean_settings, clean_topic

    done: list[str] = []
    source = folder / "market-watch.json"
    data = json.loads(source.read_text(encoding="utf-8")) if source.is_file() else {}
    now = datetime.utcnow()
    js = _json_param(conn).replace(":value", "{}")

    topics = [t for t in (clean_topic(t) for t in data.get("topics") or []) if t]
    if topics and not conn.execute(text("SELECT 1 FROM market_topics WHERE workspace_id = :ws"), {"ws": workspace_id}).first():
        for position, topic in enumerate(topics, start=1):
            conn.execute(text("INSERT INTO market_topics (workspace_id, label, core, weight, words, core_with, position, updated_at) "
                              f"VALUES (:ws, :label, :core, :weight, {js.format(':words')}, {js.format(':core_with')}, :position, :at)"),
                         {"ws": workspace_id, "label": topic["label"], "core": topic["core"], "weight": topic["weight"],
                          "words": json.dumps(topic["words"]), "core_with": json.dumps(topic["core_with"]), "position": position, "at": now})
        done.append(f"market topics ({len(topics)})")

    known = {row[0] for row in conn.execute(text("SELECT slug FROM competitors WHERE workspace_id = :ws"), {"ws": workspace_id})}
    added = 0
    for row in data.get("competitors") or []:
        slug = str(row.get("slug") or "")[:64]
        if not slug or slug in known:
            continue
        conn.execute(text("INSERT INTO competitors (workspace_id, slug, name, aliases, website, changelog_url, blog_url, pricing_url, g2_url, "
                          f"notes, active, created_at) VALUES (:ws, :slug, :name, {js.format(':aliases')}, :website, :changelog, :blog, "
                          ":pricing, :g2, :notes, :active, :at)"),
                     {"ws": workspace_id, "slug": slug, "name": str(row.get("name") or slug)[:128], "aliases": json.dumps(list(row.get("aliases") or [])),
                      "website": row.get("website") or "", "changelog": row.get("changelog_url") or "", "blog": row.get("blog_url") or "",
                      "pricing": row.get("pricing_url") or "", "g2": row.get("g2_url") or "", "notes": row.get("notes") or "",
                      "active": True, "at": now})
        known.add(slug)
        added += 1
    if added:
        done.append(f"competitors ({added})")

    names = {row[0] for row in conn.execute(text("SELECT name FROM parity_capabilities WHERE workspace_id = :ws"), {"ws": workspace_id})}
    added = 0
    for name in data.get("capabilities") or []:
        name = str(name or "")[:256]
        if name and name not in names:
            conn.execute(text("INSERT INTO parity_capabilities (workspace_id, name, source, epic_key, notes, coverage, updated_at) "
                              f"VALUES (:ws, :name, 'seed', '', '', {js.format(':coverage')}, :at)"),
                         {"ws": workspace_id, "name": name, "coverage": "{}", "at": now})
            names.add(name)
            added += 1
    if added:
        done.append(f"capabilities ({added})")

    urls = {row[0] for row in conn.execute(text("SELECT url FROM market_watches WHERE workspace_id = :ws"), {"ws": workspace_id})}
    added = 0
    for row in data.get("watches") or []:
        url = str(row.get("url") or "")[:512]
        if url.startswith("https://") and url not in urls:
            conn.execute(text("INSERT INTO market_watches (workspace_id, category, name, url, notes, active, created_at) "
                              "VALUES (:ws, :category, :name, :url, :notes, :active, :at)"),
                         {"ws": workspace_id, "category": str(row.get("category") or "industry")[:32], "name": str(row.get("name") or "")[:128],
                          "url": url, "notes": row.get("notes") or "", "active": True, "at": now})
            urls.add(url)
            added += 1
    if added:
        done.append(f"watches ({added})")

    raw = conn.execute(text("SELECT profile FROM workspaces WHERE id = :ws"), {"ws": workspace_id}).scalar()
    profile = _load(raw)
    changed = False
    wanted = clean_settings({k: data.get(k) for k in ("ambiguous_names", "news_terms", "news_region")})
    # News settings live in the workspace's `market_*` columns (migration 0043). An older migration that runs this
    # before those columns exist keeps them in the profile key `market_watch`, which 0043 then moves.
    columns = {c["name"] for c in inspect(conn).get_columns("workspaces")}
    if "market_news_region" in columns:
        row = conn.execute(text("SELECT market_ambiguous_names, market_news_terms, market_news_region FROM workspaces WHERE id = :ws"),
                           {"ws": workspace_id}).one()
        current = clean_settings({"ambiguous_names": _load_list(row[0]), "news_terms": _load_list(row[1]), "news_region": row[2]})
        merged = {key: current[key] or wanted[key] for key in current}
        if merged != current:
            js = _json_param(conn).replace(":value", "{}")
            conn.execute(text(f"UPDATE workspaces SET market_ambiguous_names = {js.format(':names')}, market_news_terms = {js.format(':terms')}, "
                              "market_news_region = :region WHERE id = :ws"),
                         {"names": json.dumps(merged["ambiguous_names"]), "terms": json.dumps(merged["news_terms"]),
                          "region": merged["news_region"], "ws": workspace_id})
            done.append("market watch settings")
    else:
        current = clean_settings(profile.get("market_watch"))
        merged = {key: current[key] or wanted[key] for key in current}
        if merged != (profile.get("market_watch") or {}) and any(merged.values()):
            profile["market_watch"], changed = merged, True
            done.append("market watch settings")
    if "competitor_pack" in profile:  # the old per-company switch: the workspace now holds its own market
        profile.pop("competitor_pack")
        changed = True
    if changed:
        _save_profile(conn, workspace_id, profile)
    return done

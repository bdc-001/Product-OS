"""Build and check the films' b-roll library (services/broll_library.py).

    python -m scripts.film_broll_library plan                       # write the default use-case plan (plan.json)
    python -m scripts.film_broll_library fill --market IN [--workspace 1] [--use-case ID] [--per-case N]
                                                                   # search, label and store clips per use case
    python -m scripts.film_broll_library import DIR --licence TEXT --tags FILE
                                                                   # add the workspace's own licensed footage
    python -m scripts.film_broll_library check                      # files, previews, licences, use cases

The library folder is FILM_BROLL_DIR (else /srv/film-broll, else backend/assets/film-broll, committed). `fill` reads the stock keys
from the environment (PIXABAY_API_KEY, PEXELS_API_KEY; never printed), runs one vision call per use case with the AI
models of the workspace it runs in (`--workspace`), and is resumable: a use case that has its clips is skipped. Stock clips
keep their licence record (provider, author, page); imported footage must be licensed for customers' published films.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from app.logging_setup import configure_logging
from app.services import broll_library

# A generic starter set for business software films: the moments a buyer's day is made of. Edit plan.json to change it.
DEFAULT_PLAN = [
    {"id": "late-at-desk", "look_for": "one person working late alone at an office desk, screen light on the face or hands", "search": ["office late night", "working late desk", "tired employee laptop"], "clips": 4},
    {"id": "hands-at-work", "look_for": "close-up of hands typing, scrolling or writing at a laptop, no face", "search": ["hands typing laptop", "hands keyboard close", "scrolling trackpad"], "clips": 4},
    {"id": "team-review", "look_for": "a small team in a meeting room reviewing numbers together around a laptop or screen", "search": ["team meeting laptop", "business meeting review", "colleagues discussing"], "clips": 4},
    {"id": "manager-reading", "look_for": "a manager reading a report or dashboard with concentration", "search": ["manager reading report", "businesswoman reading", "analyst screen"], "clips": 4},
    {"id": "busy-office-floor", "look_for": "a busy open-plan office: rows of people working at desks and screens", "search": ["open plan office", "busy office team", "employees working desks"], "clips": 4},
    {"id": "support-call", "look_for": "one person on a headset or video call at a desk, helping a customer", "search": ["customer support call", "headset video call desk", "helpdesk employee"], "clips": 4},
    {"id": "customer-on-phone", "look_for": "a customer talking on a mobile phone in everyday life", "search": ["person talking phone", "phone call street", "woman phone call home"], "clips": 4},
    {"id": "office-morning", "look_for": "an office in the morning: people arriving, coffee, a workday starting", "search": ["office morning", "employees arriving office", "coworking morning"], "clips": 4},
    {"id": "relief-at-desk", "look_for": "a person at a desk relaxing with relief or a small win, problem solved", "search": ["relieved employee", "success at desk", "happy office worker laptop"], "clips": 4},
]


class _EnvKeys:
    """Settings with the stock keys from the environment (never stored)."""

    def __getattr__(self, name):
        if name in ("pixabay_api_key", "pexels_api_key"):
            return os.environ.get(name.upper(), "")
        from app.config import settings

        return getattr(settings, name)


def cmd_plan(_args) -> None:
    folder = broll_library.library_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "plan.json"
    if target.exists():
        print(f"{target} exists; edit it to change the use cases.")
        return
    target.write_text(json.dumps({"use_cases": DEFAULT_PLAN}, indent=1), encoding="utf-8")
    print(f"wrote {target} ({len(DEFAULT_PLAN)} use cases)")


def cmd_fill(args) -> None:
    from app.services import film_broll

    film_broll.settings = _EnvKeys()
    cases = [c for c in broll_library.plan() if not args.use_case or c["id"] == args.use_case]
    if not cases:
        sys.exit("No use cases: run `plan` first (or check --use-case).")
    from app.database import SessionLocal
    from app.workspaces import in_workspace

    db = SessionLocal()
    with in_workspace(db, args.workspace):
        for case in cases:
            added = broll_library.fill_use_case(case, args.market, keep=args.per_case)
            print(f"{case['id']}: +{len(added)}", flush=True)


def cmd_import(args) -> None:
    from app.services.broll_library import _store  # noqa: F401  (same storage rules)

    source = Path(args.dir)
    tags = json.loads(Path(args.tags).read_text(encoding="utf-8"))
    data = broll_library.manifest()
    folder = broll_library.library_dir()
    for name, meta in tags.items():
        path = source / name
        if not path.is_file():
            print(f"skip {name}: not found")
            continue
        clip_id = (meta.get("id") or Path(name).stem)[:80]
        (folder / "clips").mkdir(parents=True, exist_ok=True)
        target = folder / "clips" / f"{clip_id}{path.suffix.lower()}"
        shutil.copyfile(path, target)
        data["clips"].append({"id": clip_id, "file": str(target.relative_to(folder)), "preview": meta.get("preview") or "",
                              "use_cases": meta.get("use_cases") or [], "look": meta.get("look") or "", "people": meta.get("people") or {},
                              "market_fit": meta.get("market_fit") or {}, "sharp": True, "seconds": meta.get("seconds") or 0,
                              "width": meta.get("width") or 0, "height": meta.get("height") or 0,
                              "licence": {"provider": "own", "licence": args.licence, "page_url": meta.get("page_url") or "own footage"},
                              "added_at": datetime.utcnow().isoformat(timespec="seconds")})
    broll_library.save_manifest(data)
    print("imported; run `check`")


def cmd_check(_args) -> None:
    problems = broll_library.check()
    clips = broll_library.manifest()["clips"]
    per_case: dict[str, int] = {}
    for clip in clips:
        for case in clip.get("use_cases") or []:
            per_case[case] = per_case.get(case, 0) + 1
    print(f"{len(clips)} clips; per use case: {json.dumps(per_case)}")
    for p in problems:
        print("-", p)
    sys.exit(1 if problems else 0)


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    f = sub.add_parser("fill")
    f.add_argument("--market", required=True, help="country code the people should fit, e.g. IN")
    f.add_argument("--workspace", type=int, default=1, help="the workspace whose AI models label the clips")
    f.add_argument("--use-case")
    f.add_argument("--per-case", type=int)
    i = sub.add_parser("import")
    i.add_argument("dir")
    i.add_argument("--licence", required=True)
    i.add_argument("--tags", required=True)
    sub.add_parser("check")
    args = parser.parse_args()
    {"plan": cmd_plan, "fill": cmd_fill, "import": cmd_import, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    main()

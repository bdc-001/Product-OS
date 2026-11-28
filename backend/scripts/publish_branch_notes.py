"""Write release notes for hand-scoped features on a release branch and publish them to Drive.

Spec (JSON):
  {"branch": "release/2026-09-26", "base": "release/2026-09-19", "notes": [
    {"key": "...", "folder": "<Release Notes subfolder>",
     "feature": {"name", "what", "why", "modules"},
     "commits": ["<sha>", ... oldest first],
     "files": ["<path>" | {"path", "limit", "commit", "lines"}],
     "ui": ["<component path>", ...]}]}

Each note becomes a template copy at Release Notes/<folder>/<Title> - Release Note. Re-running
rewrites the same docs (ids kept in state.json beside the spec). Does not touch the sheet.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services.codebase import codebase_root
from app.services.gdocs import _drive
from app.services.gdrive import ensure_year_folder
from app.services.release_note import ASSETS_ROOT, _git_out, curated_evidence, generate_note, prepare_images, slug
from publish_sheet_release_notes import FOLDER, TRANSIENT, capture, doc_url, find_doc, log, publish_with_retry


def resolve(ref: str) -> str:
    repo = codebase_root()
    for candidate in (f"origin/{ref}", ref):
        sha = _git_out(repo, "rev-parse", "--verify", f"{candidate}^{{commit}}").strip()
        if sha:
            return sha
    raise SystemExit(f"Unknown ref {ref!r} in {repo}")


def write_one(item: dict, base: str, head: str, state: dict) -> dict:
    feature = dict(item["feature"])
    key = item["key"]
    work = ASSETS_ROOT / "branch" / slug(key)
    evidence = curated_evidence(head, item.get("commits") or [], item.get("files") or [])
    log(f"{key}: {len(evidence['commits'])} commits, {len(evidence['files'])} files; screenshots")
    shots = []
    try:
        shots = capture(feature, item.get("ui") or [], work / "raw", f"{base}..{head}")
    except Exception as exc:
        log(f"{key}: screenshots failed ({str(exc)[:120]}); continuing without them")
    log(f"{key}: writing note with {len(shots)} screenshots")
    note, error = generate_note(feature, evidence, shots)
    if error:
        return {"status": "failed", "error": error}
    note = copy.deepcopy(note)
    images = prepare_images(note, shots, work)
    drive = _drive()
    folder = ensure_year_folder(drive, FOLDER, item["folder"])
    doc_name = f"{note['title']} - Release Note"
    clash = find_doc(drive, folder, doc_name)
    if clash and clash != state.get("doc_id"):
        return {"status": "failed", "error": f"{doc_name!r} already exists in {item['folder']}; not overwriting a doc this script did not create."}
    doc_id, uploaded, warnings = publish_with_retry(note, images, folder, doc_name, state.get("doc_id") or "", key)
    (work / "note.json").write_text(json.dumps(note, indent=1, ensure_ascii=False))
    return {
        "status": "written",
        "doc_id": doc_id,
        "doc_name": doc_name,
        "url": doc_url(doc_id),
        "screenshots": len([i for i in uploaded if i["kind"] == "shot"]),
        "figures": len([i for i in uploaded if i["kind"] != "shot"]),
        "sections": [s["heading"] for s in note["sections"]],
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--only", default="", help="Comma-separated note keys to (re)write.")
    args = parser.parse_args()

    spec = json.loads(args.spec.read_text())
    state_path = args.spec.with_name("state.json")
    states = json.loads(state_path.read_text()) if state_path.is_file() else {}
    head = resolve(spec["branch"])
    base = _git_out(codebase_root(), "merge-base", resolve(spec["base"]), head).strip()
    wanted = {k.strip() for k in args.only.split(",") if k.strip()}
    notes = [n for n in spec["notes"] if not wanted or n["key"] in wanted]
    log(f"{spec['branch']} {head[:10]} (base {base[:10]}): {', '.join(n['key'] for n in notes)}")

    def run(item: dict) -> None:
        started = time.time()
        for attempt in range(2):
            try:
                result = write_one(item, base, head, states.get(item["key"], {}))
                break
            except Exception as exc:
                result = {"status": "failed", "error": str(exc)[:400]}
                if attempt or not any(t in str(exc) for t in TRANSIENT):
                    break
                time.sleep(20)
        states[item["key"]] = {**states.get(item["key"], {}), **result, "seconds": round(time.time() - started)}
        state_path.write_text(json.dumps(states, indent=1, ensure_ascii=False))
        log(f"NOTE {item['key']}: {result['status']} {result.get('url') or result.get('error') or ''}")

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run, notes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

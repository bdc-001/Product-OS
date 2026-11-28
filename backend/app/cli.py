"""Command line for local installs, manual runs (for example the Daily sync) and the worker container.

    python -m app migrate
    python -m app pipelines [--workspace <slug>]
    python -m app run daily-sync [--workspace <slug>] [--params '{"key": "value"}'] [--trigger schedule]
    python -m app worker
    python -m app seed-workspace --workspace <slug> [--seed scripts/<name>_seed.py] [--dry-run] [--overwrite]
    python -m app alert-test
    python -m app bootstrap-internal --email <owner email>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app import models as _models  # noqa: F401

TERMINAL = {"completed", "failed", "cancelled"}


def _workspace_id(slug: str) -> int:
    from app import context
    from app.database import SessionLocal
    from app.workspaces import local_workspace

    with context.system():
        db = SessionLocal()
        try:
            row = local_workspace(db, slug)
            if row is None:
                raise SystemExit(f"No workspace with slug {slug!r}." if slug else "No workspace yet. Start the API once to create one.")
            return row.id
        finally:
            db.close()


def _user_id(email: str) -> int | None:
    """The member a personal pipeline (Jira/Cliq sync, briefing, roadmap) runs for, by email."""
    if not email:
        return None
    from app import context
    from app.database import SessionLocal
    from app.models import User

    with context.system():
        db = SessionLocal()
        try:
            row = db.query(User).filter(User.email == email.strip()).first()
            if row is None:
                raise SystemExit(f"No user with email {email!r}.")
            return row.id
        finally:
            db.close()


def _summary(run) -> dict:
    from app.services.jobs import ordered_steps

    steps = {}
    for name, step in ordered_steps(run.steps).items():
        step = step if isinstance(step, dict) else {}
        steps[name] = {k: (v[:300] if isinstance(v, str) else v) for k, v in step.items() if isinstance(v, (str, int, float, bool)) or v is None}
    return {
        "run_id": run.id,
        "pipeline": run.pipeline_id,
        "status": run.status,
        "error": run.error or "",
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "steps": steps,
    }


def cmd_migrate(_args) -> int:
    from app.bootstrap import bootstrap

    bootstrap()
    print("Database is at the latest revision.")
    return 0


def cmd_pipelines(args) -> int:
    from app.bootstrap import bootstrap
    from app.database import SessionLocal
    from app.pipelines.registry import catalog
    from app.workspaces import in_workspace

    bootstrap()
    db = SessionLocal()
    try:
        with in_workspace(db, _workspace_id(args.workspace)):
            for item in catalog(db):
                missing = ", ".join(item["readiness"]["missing"])
                print(f"{item['id']:<20} {item['status']:<18} {missing}")
    finally:
        db.close()
    return 0


def cmd_run(args) -> int:
    from app.bootstrap import bootstrap
    from app.database import SessionLocal
    from app.pipelines.registry import PipelineNotReady, start_pipeline
    from app.services.jobs import get_job
    from app.workspaces import in_workspace

    bootstrap()
    params = json.loads(args.params) if args.params else {}
    deadline = time.monotonic() + args.timeout * 60
    db = SessionLocal()
    try:
        with in_workspace(db, _workspace_id(args.workspace), user_id=_user_id(args.user)):
            try:
                run = start_pipeline(db, args.pipeline, trigger=args.trigger, params=params, started_by="cli", inline=True)
            except (KeyError, PipelineNotReady) as exc:
                print(json.dumps({"status": "not_started", "error": str(exc)}, indent=2))
                return 2
            run_id = run.id
            while True:
                db.expire_all()
                row = get_job(db, run_id)
                if row is None or row.status in TERMINAL:
                    break
                if time.monotonic() > deadline:
                    summary = {**_summary(row), "status": "timeout", "error": f"Still {row.status} after {args.timeout} minutes."}
                    print(json.dumps(summary, indent=2, default=str))
                    if args.summary_file:
                        Path(args.summary_file).write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
                    return 1
                time.sleep(2)
            summary = _summary(row)
            print(json.dumps(summary, indent=2, default=str))
            if args.summary_file:
                Path(args.summary_file).write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
            return 0 if row is not None and row.status == "completed" else 1
    finally:
        db.close()


def cmd_worker(_args) -> int:
    from app.pipelines.worker import main as worker_main

    worker_main()
    return 0


def cmd_seed_workspace(args) -> int:
    """Apply a workspace seed (scripts/<name>_seed.py) to an existing workspace. Prints names, never values."""
    from app.bootstrap import bootstrap
    from app.database import SessionLocal
    from app.services.workspace_seed import apply_seed, load_seed
    from app.workspaces import in_workspace

    bootstrap()
    try:
        seed = load_seed(args.seed)
    except ValueError as exc:
        print(json.dumps({"status": "not_seeded", "error": str(exc)}, indent=2))
        return 2
    try:
        workspace_id = _workspace_id(args.workspace)
    except SystemExit as exc:
        print(json.dumps({"status": "not_seeded", "error": f"{exc} Create it first from the internal console."}, indent=2))
        return 2
    db = SessionLocal()
    try:
        with in_workspace(db, workspace_id):
            try:
                report = apply_seed(db, seed, overwrite=args.overwrite, dry_run=args.dry_run, actor="cli:seed-workspace")
            except ValueError as exc:
                db.rollback()
                print(json.dumps({"status": "not_seeded", "error": str(exc)}, indent=2))
                return 2
        status = "dry_run" if args.dry_run else ("seeded" if report["changed"] else "unchanged")
        print(json.dumps({"status": status, **report}, indent=2, default=str))
        return 0
    finally:
        db.close()


def cmd_alert_test(_args) -> int:
    """Post a test message to ALERT_WEBHOOK_URL. Prints only whether it was delivered (never the URL)."""
    from app.services import alerts

    if not alerts.webhook_url():
        print(json.dumps({"status": "not_configured", "error": "Set ALERT_WEBHOOK_URL (an https:// webhook URL)."}, indent=2))
        return 2
    if not alerts.enabled():
        print(json.dumps({"status": "invalid", "error": "ALERT_WEBHOOK_URL must start with https://."}, indent=2))
        return 2
    delivered = alerts.send(alerts.test_message())
    print(json.dumps({"status": "sent" if delivered else "failed"}, indent=2))
    return 0 if delivered else 1


def cmd_bootstrap_internal(args) -> int:
    """Create the internal (operator) workspace when it is missing and invite its first owner (fresh start,
    AUTH_MODE=native). Prints whether the email was sent, never the link."""
    from app import context
    from app.bootstrap import bootstrap
    from app.database import SessionLocal
    from app.internal import internal_slug
    from app.invitations import InviteRejected, create_invite, send_invite
    from app.models import Workspace
    from app.workspaces import create_workspace

    bootstrap()
    slug = internal_slug()
    db = SessionLocal()
    try:
        with context.system():
            ws = db.query(Workspace).filter(Workspace.slug == slug).one_or_none()
            created = ws is None
            if created:
                ws = create_workspace(db, args.name or "Loop internal", slug=slug)
                if ws.slug != slug:
                    print(json.dumps({"status": "failed", "error": f"The address {slug!r} is taken."}, indent=2))
                    return 2
            try:
                row = create_invite(db, ws, args.email, "owner", None)
            except InviteRejected as exc:
                db.rollback()
                print(json.dumps({"status": "failed", "error": str(exc)}, indent=2))
                return 2
            db.commit()
            sent = send_invite(row, ws, None)
        print(json.dumps({"status": "invited", "workspace": slug, "created": created, "email": row.email, "email_sent": sent}, indent=2))
        return 0 if sent else 1
    finally:
        db.close()


def main(argv: list[str] | None = None) -> None:
    from app.logging_setup import configure_logging

    configure_logging()  # logs go to stderr; the JSON summary stays alone on stdout
    parser = argparse.ArgumentParser(prog="python -m app")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("migrate", help="Apply database migrations.").set_defaults(fn=cmd_migrate)

    listing = sub.add_parser("pipelines", help="List pipelines and their readiness.")
    listing.add_argument("--workspace", default="")
    listing.set_defaults(fn=cmd_pipelines)

    run = sub.add_parser("run", help="Run one pipeline now in this process and wait for it.")
    run.add_argument("pipeline")
    run.add_argument("--workspace", default="")
    run.add_argument("--user", default="", help="Member email, for personal pipelines (their own Jira and Cliq).")
    run.add_argument("--params", default="")
    run.add_argument("--trigger", default="manual", choices=("manual", "schedule"))
    run.add_argument("--timeout", type=int, default=180, help="Minutes to wait before giving up.")
    run.add_argument("--summary-file", default="", help="Also write the JSON summary here.")
    run.set_defaults(fn=cmd_run)

    seed = sub.add_parser("seed-workspace", help="Fill an existing workspace with a seed's settings (no secrets). Safe to re-run.")
    seed.add_argument("--workspace", required=True, help="Workspace address (slug). Create the workspace first.")
    seed.add_argument("--seed", default="", help="Seed file, e.g. scripts/acme_seed.py (default: the only scripts/*_seed.py).")
    seed.add_argument("--dry-run", action="store_true", help="Show what would change; write nothing.")
    seed.add_argument("--overwrite", action="store_true", help="Seeded values replace values already set.")
    seed.set_defaults(fn=cmd_seed_workspace)

    sub.add_parser("worker", help="Run the queue worker (and the scheduler when RUN_SCHEDULER is on).").set_defaults(fn=cmd_worker)
    sub.add_parser("alert-test", help="Send a test message to the failure-alert webhook (ALERT_WEBHOOK_URL).").set_defaults(fn=cmd_alert_test)

    internal = sub.add_parser("bootstrap-internal", help="Create the internal workspace if missing and invite its first owner (native sign-in).")
    internal.add_argument("--email", required=True, help="The first owner's work email (Google or Microsoft for SSO-only domains).")
    internal.add_argument("--name", default="", help="Workspace name when it is created (default: Loop internal).")
    internal.set_defaults(fn=cmd_bootstrap_internal)

    args = parser.parse_args(argv)
    sys.exit(args.fn(args))

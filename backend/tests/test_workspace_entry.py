"""Sign in, then type the workspace: it opens only for its members; pages and API stay on it."""

import uuid

from app import auth, context
from app.api.routers import session as session_router
from app.storage import workspaces_root
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def _enter(client, who, workspace):
    return client.post("/api/workspaces/enter", headers=_headers(who), json={"workspace": workspace})


def test_a_member_enters_by_address_or_name(native, client):
    slug = f"acme-{uuid.uuid4().hex[:6]}"
    signed_in(slug, "owner")
    who = signed_in(slug, "admin", enter=False)
    from app.database import SessionLocal
    from app.models import Workspace

    with context.system(), SessionLocal() as db:
        ws = db.query(Workspace).filter(Workspace.slug == slug).one()
        ws.name = "Acme Lending"
        db.commit()
    by_slug = _enter(client, who, f"  {slug.upper()} ")
    assert by_slug.status_code == 200 and by_slug.json() == {"slug": slug, "organization_id": None, "name": "Acme Lending", "support": False}
    assert _enter(client, who, "acme lending").json()["slug"] == slug
    assert client.get("/api/me", headers=_headers(who)).json()["workspace"]["slug"] == slug  # the session holds it now


def test_unknown_and_foreign_workspaces_get_the_same_answer(native, client):
    foreign = signed_in(role="owner")
    who = signed_in(role="member", enter=False)
    missing = _enter(client, who, "does-not-exist")
    theirs = _enter(client, who, foreign.slug)
    assert missing.status_code == theirs.status_code == 404
    assert missing.json() == theirs.json() == {"detail": session_router.NOT_FOUND}


def test_reserved_addresses_are_refused(native, client):
    who = signed_in(role="", enter=False)  # signed in, no workspace of their own yet
    for address in ("marketing", "sign-in", "accept-invite", "workspace", "internal"):
        response = client.post("/api/auth/workspaces", headers=_headers(who), json={"workspace_name": "Team", "workspace_address": address})
        assert response.status_code == 422, address


def test_requests_must_match_the_workspace_in_the_page_url(native, client):
    who = signed_in(role="admin")
    ok = client.get("/api/me", headers=_headers(who, workspace=who.slug))
    assert ok.status_code == 200 and ok.json()["workspace"]["slug"] == who.slug
    other = client.get("/api/me", headers=_headers(who, workspace="another-workspace"))
    assert other.status_code == 409 and other.json()["detail"] == auth.WORKSPACE_CHANGED


def test_files_live_in_a_folder_named_by_workspace_id_and_old_folders_move(tmp_path):
    from app.storage import WorkspaceDir

    slug = f"legacy-{uuid.uuid4().hex[:6]}"
    wid = 900000 + int(uuid.uuid4().int % 10000)
    old = workspaces_root() / slug
    (old / "marketing").mkdir(parents=True)
    (old / "marketing" / "kept.txt").write_text("hello")
    with context.use(context.WorkspaceContext(id=wid, slug=slug)):
        path = WorkspaceDir("marketing", "kept.txt").path()
    assert path == workspaces_root() / f"ws-{wid}" / "marketing" / "kept.txt"
    assert path.read_text() == "hello" and not old.exists()

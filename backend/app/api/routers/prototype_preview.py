"""The built prototype, served from a signed link in a sandbox of its own.

Prototype code is written by the model or by any workspace member, and it runs in whoever opens the
preview. Every page here carries `Content-Security-Policy: sandbox` without `allow-same-origin`, so
the browser gives it an opaque origin: it cannot read the app's cookies or call the app's API as the
viewer, even when the link is opened directly. An opaque origin sends no cookies either, so these
routes do not use the session; the HMAC key in the path is what grants access to one prototype.
"""

from __future__ import annotations

import html as html_lib
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app import context
from app.errors import error_detail
from app.database import SessionLocal
from app.models import Workspace
from app.services.prototype import preview_target, prototype_tree
from app.services.prototype_runtime import BUILDING, FAILED, PreviewState, preview_asset, preview_link, valid_preview_key
from app.workspaces import build_context

router = APIRouter()

SANDBOX = "sandbox allow-scripts allow-forms allow-popups allow-modals allow-downloads"
# The sandboxed page is a different origin from the files it loads; module scripts need CORS.
OPEN = {"Access-Control-Allow-Origin": "*", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
PAGE = {**OPEN, "Cache-Control": "no-store", "Content-Security-Policy": SANDBOX}

# An opaque origin has no localStorage or sessionStorage (reading them throws), and prototypes often
# keep UI state there. Swap in an in-memory stand-in before the prototype's scripts run.
STORAGE_SHIM = (
    "<script>(function(){function mem(){var d={};return{getItem:function(k){return k in d?d[k]:null},"
    "setItem:function(k,v){d[k]=String(v)},removeItem:function(k){delete d[k]},clear:function(){d={}},"
    "key:function(i){return Object.keys(d)[i]||null},get length(){return Object.keys(d).length}}}"
    "['localStorage','sessionStorage'].forEach(function(n){try{window[n].length}catch(e){"
    "try{Object.defineProperty(window,n,{value:mem(),configurable:true})}catch(_){}}})})();</script>"
)

PREVIEW_PAGE_STYLE = (
    "html,body{height:100%;margin:0}"
    "body{display:flex;align-items:center;justify-content:center;background:#f7f7f8;color:#374151;"
    "font-family:Figtree,Inter,system-ui,-apple-system,sans-serif}"
    ".card{max-width:560px;padding:32px;text-align:center}"
    "h1{font-size:17px;font-weight:600;margin:16px 0 6px;color:#111827}"
    "p{font-size:14px;line-height:1.5;margin:4px 0;color:#6b7280}"
    ".spin{width:28px;height:28px;margin:0 auto;border:3px solid #e5e7eb;border-top-color:#2563eb;"
    "border-radius:50%;animation:spin .8s linear infinite}"
    "@keyframes spin{to{transform:rotate(360deg)}}"
    "pre{text-align:left;white-space:pre-wrap;word-break:break-word;max-height:50vh;overflow:auto;"
    "background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:12px;font-size:12px;color:#991b1b}"
    "a.button{display:inline-block;margin-top:14px;padding:8px 16px;border-radius:999px;background:#111827;"
    "color:#fff;text-decoration:none;font-size:13px}"
)


@contextmanager
def _workspace(workspace_id: int, prototype_id: int, key: str) -> Iterator[None]:
    """Run inside the link's workspace, after checking the link's key."""
    if not valid_preview_key(workspace_id, prototype_id, key):
        raise HTTPException(status_code=404, detail="Preview not found")
    db = SessionLocal()
    try:
        with context.system():
            ws = db.get(Workspace, workspace_id)
            ctx = build_context(db, ws) if ws else None
    finally:
        db.close()
    if ctx is None:
        raise HTTPException(status_code=404, detail="Preview not found")
    with context.use(ctx):
        yield


def _state(workspace_id: int, prototype_id: int, key: str, retry: bool = False) -> PreviewState:
    with _workspace(workspace_id, prototype_id, key):
        db = SessionLocal()
        try:
            return preview_target(db, prototype_id, preview_link(workspace_id, prototype_id), retry=retry)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=error_detail(exc, 500)) from exc
        finally:
            db.close()


def _page(body: str, script: str = "") -> HTMLResponse:
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>Prototype preview</title><style>{PREVIEW_PAGE_STYLE}</style></head>"
        f"<body><div class='card'>{body}</div>{script}</body></html>"
    )
    return HTMLResponse(content=html, headers=PAGE)


def _building_page(status_url: str) -> HTMLResponse:
    """Shown while Vite builds; it polls the build status and reloads once the preview is ready.

    The reload drops `?retry=1`, so a build that fails again shows its error instead of retrying forever.
    """
    body = (
        "<div class='spin'></div><h1>Building preview…</h1>"
        "<p>Applying the latest changes. This usually takes a few seconds.</p>"
        "<p id='waited'></p>"
    )
    script = (
        "<script>(function(){"
        "var started=Date.now(),misses=0,note=document.getElementById('waited');"
        "function tick(){"
        "var seconds=Math.round((Date.now()-started)/1000);"
        "note.textContent=misses>2?'Still waiting for the server to respond…':(seconds>=5?seconds+' seconds':'');"
        f"fetch({status_url!r},{{cache:'no-store',credentials:'omit'}})"
        ".then(function(r){if(!r.ok)throw new Error(r.status);return r.json();})"
        ".then(function(s){misses=0;if(s.status!=='building'){location.replace(location.pathname);}else{setTimeout(tick,1000);}})"
        ".catch(function(){misses++;setTimeout(tick,2000);});"
        "}"
        "setTimeout(tick,800);"
        "})();</script>"
    )
    return _page(body, script)


def _failed_page(error: str) -> HTMLResponse:
    body = (
        "<h1>The preview could not be built</h1>"
        "<p>Fix the code, or ask the assistant to fix the error below, and the preview rebuilds.</p>"
        f"<pre>{html_lib.escape(error or 'The build failed without an error message.')}</pre>"
        "<a class='button' href='?retry=1'>Try again</a>"
    )
    return _page(body)


def _with_shim(page: str) -> str:
    head = page.find("<head>")
    if head < 0:
        return STORAGE_SHIM + page
    return page[: head + 6] + STORAGE_SHIM + page[head + 6 :]


@router.get("/prototype-preview/{workspace_id}/{prototype_id}/{key}")
def preview_page(workspace_id: int, prototype_id: int, key: str, retry: bool = False):
    """The built prototype page, or a building / failed page meanwhile."""
    state = _state(workspace_id, prototype_id, key, retry)
    status_url = f"{preview_link(workspace_id, prototype_id)}/status"
    if state.status == BUILDING:
        return _building_page(status_url)
    if state.status == FAILED:
        return _failed_page(state.error)
    try:
        page = state.index.read_text(encoding="utf-8")
    except OSError:  # pruned between the check and the read; the next load rebuilds it
        return _building_page(status_url)
    return HTMLResponse(content=_with_shim(page), headers=PAGE)


@router.get("/prototype-preview/{workspace_id}/{prototype_id}/{key}/status")
def preview_status(workspace_id: int, prototype_id: int, key: str):
    state = _state(workspace_id, prototype_id, key)
    return JSONResponse({"status": state.status, "error": state.error}, headers={**OPEN, "Cache-Control": "no-store"})


@router.get("/prototype-preview/{workspace_id}/{prototype_id}/{key}/b/{version}/{path:path}")
def preview_file(workspace_id: int, prototype_id: int, key: str, version: str, path: str):
    """A script, stylesheet or image from a finished build. Its URL holds the build version, so it never changes."""
    with _workspace(workspace_id, prototype_id, key):
        db = SessionLocal()
        try:
            root: Path = prototype_tree(db, prototype_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=error_detail(exc, 500)) from exc
        finally:
            db.close()
        found = preview_asset(root, version, path)
    if not found:
        raise HTTPException(status_code=404, detail="Preview file not found")
    headers = {**OPEN, "Cache-Control": "private, max-age=31536000, immutable"}
    if found.suffix.lower() in {".html", ".htm", ".svg"}:
        headers["Content-Security-Policy"] = SANDBOX  # documents opened from the build stay sandboxed too
    return FileResponse(found, headers=headers)

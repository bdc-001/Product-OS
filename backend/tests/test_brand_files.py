"""AC-4640 slice 1: brand content is workspace data. Logos, example pages and film references are uploads tracked
in `brand_files`; design and film guides are the workspace's own (or Loop's built-in); nothing is picked by company
in code, and designs work without example pages."""

import io
import re
import uuid
from pathlib import Path

import pytest
from PIL import Image

from app.services import brand, brand_files
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

APP = Path(__file__).resolve().parents[1] / "app"


def _png(size=(40, 56)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (10, 20, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


def _upload(client, who, kind, data, name="page.png"):
    return client.post(f"/api/design-system/references/{kind}", headers=_headers(who), files={"file": (name, data, "image/png")})


def test_example_pages_are_uploaded_capped_and_served_safely(native, client):
    slug = f"brand-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    assert client.get("/api/design-system/references", headers=_headers(member)).json()["reference-brief"] == []
    assert _upload(client, member, "reference-brief", _png()).status_code == 403          # brand.manage only
    assert _upload(client, owner, "reference-brief", b"not an image").status_code == 422
    assert _upload(client, owner, "reference-other", _png()).status_code == 404
    for i in range(brand_files.MAX_REFERENCES):
        assert _upload(client, owner, "reference-brief", _png(), name=f"page-{i}.png").status_code == 201
    full = _upload(client, owner, "reference-brief", _png())
    assert full.status_code == 422 and "at most" in full.json()["detail"]
    listed = client.get("/api/design-system/references", headers=_headers(member)).json()["reference-brief"]
    assert [row["name"] for row in listed] == [f"page-{i}.png" for i in range(brand_files.MAX_REFERENCES)]
    served = client.get(f"/api/design-system/references/file/{listed[0]['id']}", headers=_headers(member))
    assert served.status_code == 200 and served.headers["x-content-type-options"] == "nosniff"
    assert served.headers["content-type"] == "image/png"
    assert client.delete(f"/api/design-system/references/{listed[0]['id']}", headers=_headers(owner)).status_code == 200
    assert len(client.get("/api/design-system/references", headers=_headers(owner)).json()["reference-brief"]) == brand_files.MAX_REFERENCES - 1


def test_a_workspace_keeps_its_own_guides(native, client):
    slug = f"guide-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    files = {f["name"]: f for f in client.get("/api/design-system/guides", headers=_headers(member)).json()["files"]}
    assert set(files) == set(brand.GUIDE_FILES) and not files["marketing-design.md"]["custom"]
    assert client.put("/api/design-system/guides/marketing-design.md", headers=_headers(member), json={"text": "x"}).status_code == 403
    assert client.put("/api/design-system/guides/unknown.md", headers=_headers(owner), json={"text": "x"}).status_code == 404
    saved = client.put("/api/design-system/guides/marketing-design.md", headers=_headers(owner), json={"text": "OUR DESIGN RULES"})
    files = {f["name"]: f for f in saved.json()["files"]}
    assert files["marketing-design.md"]["custom"] and files["marketing-design.md"]["text"] == "OUR DESIGN RULES"
    back = client.put("/api/design-system/guides/marketing-design.md", headers=_headers(owner), json={"text": "  "})
    assert not {f["name"]: f for f in back.json()["files"]}["marketing-design.md"]["custom"]   # empty = Loop's again


def test_guides_and_example_content_come_from_the_workspace(monkeypatch):
    profile = {"collateral_guides": {"marketing-design.md": "WORKSPACE GUIDE", "evil.md": "ignored"},
               "collateral_exemplars": {"deck": {"title": "Ours"}}}
    monkeypatch.setattr(brand, "_profile", lambda: profile)
    assert brand.artifact_text("marketing-design.md") == "WORKSPACE GUIDE"
    assert brand.artifact_text("brief.css") == (brand.STATIC / "brief.css").read_text(encoding="utf-8")
    assert set(brand.guides()) == {"marketing-design.md"}
    from app.services.feature_artifacts import _exemplar

    assert _exemplar("deck", {"title": "default"}) == {"title": "Ours"}
    assert _exemplar("brief", {"title": "default"}) == {"title": "default"}


def test_design_works_without_example_pages(monkeypatch, tmp_path):
    """compose_design no longer fails when a workspace has no example pages; the prompt tells the model so."""
    from app.services import marketing_design

    calls = []
    monkeypatch.setattr(brand_files, "reference_paths", lambda kind: [])
    monkeypatch.setattr(marketing_design, "chat_json", lambda surface, prompt, payload, **kw: calls.append((surface, prompt, kw)) or {"html": ""})
    monkeypatch.setattr(marketing_design, "prepare_design", lambda html: "<html>ok</html>")
    assert marketing_design.compose_design("feature_brief", {"title": "x"}, tmp_path) == "<html>ok</html>"
    assert calls and all(kw["images"] == [] for _, _, kw in calls)
    assert "NO EXAMPLE PAGES" in calls[0][1]


def test_logos_have_no_company_fallback(workspace_context, monkeypatch, tmp_path):
    monkeypatch.setattr(brand, "workspace_path", lambda *parts: tmp_path.joinpath(*parts))
    assert brand.brand_asset("logo-dark") is None and brand.logo_data_uri(dark=True).startswith("data:image/svg+xml")
    (tmp_path / "brand").mkdir()
    (tmp_path / "brand" / "logo-dark.svg").write_text("<svg/>")
    assert brand.brand_asset("logo-dark") == tmp_path / "brand" / "logo-dark.svg"


def test_no_runtime_code_reads_seed_assets_or_brand_packs():
    """Company content lives in each workspace (and its seed folder), never in runtime code (AC-4640)."""
    found = []
    for path in APP.rglob("*.py"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            # Using the seed folder or a pack as a path (docstrings may name the ASSETS convention).
            if re.search(r"[\"']seed_assets|brand_pack\(|pack_default\(|static/artifacts/packs|-pronunciation\.json", line):
                found.append(f"{path.relative_to(APP.parent)}:{number}: {line.strip()[:100]}")
    assert found == []
    assert not (APP / "static" / "artifacts" / "packs").exists() and not (APP / "static" / "artifacts" / "references").exists()

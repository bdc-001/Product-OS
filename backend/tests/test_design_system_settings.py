"""AC-4629: the rest of the workspace design system — favicon/icon, secondary colour, wider contrast checks, a type
size scale, the workspace's own fonts (uploaded or Google Fonts), spacing density, button and card styles, cover and
page templates, post and slide previews, numbered versions, and the generators that still had fixed styles."""

import io
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from PIL import Image

from app import context
from app.database import SessionLocal
from app.models import Workspace
from app.services import collateral_design as design
from app.workspaces import in_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

FONTS = Path(__file__).resolve().parents[1] / "app" / "fonts"


def _png(size=(60, 60), colour=(10, 20, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


@contextmanager
def _inside(slug: str):
    """Run service code inside the workspace a test signed in to."""
    with context.system():
        probe = SessionLocal()
        wid = probe.query(Workspace.id).filter(Workspace.slug == slug).scalar()
        probe.close()
    db = SessionLocal()
    try:
        with in_workspace(db, wid):
            yield db
    finally:
        db.close()


def _system(**changes) -> dict:
    raw = design.LOOP_DEFAULT.model_dump()
    for path, value in changes.items():
        group, field = path.split("__")
        raw[group][field] = value
    return raw


# --- tokens -----------------------------------------------------------------------------------------------------

def test_the_default_scale_keeps_todays_document_sizes_and_a_new_scale_replaces_them():
    t = design.tokens(design.LOOP_DEFAULT)
    assert t["--fs-base"] == "13.5px" and "--fs-h1" not in t and "--gap" not in t   # brief.css keeps its own sizes
    bigger = design.DesignSystem.model_validate(_system(typography__base_size=16, typography__scale=1.333))
    t = design.tokens(bigger)
    assert t["--fs-base"] == "16px" and t["--fs-body"] == "16px" and float(t["--fs-h1"][:-2]) > float(t["--fs-h2"][:-2]) > 16
    with pytest.raises(Exception):
        design.DesignSystem.model_validate(_system(typography__scale=1.9))


def test_density_buttons_cards_and_secondary_become_tokens():
    ds = design.DesignSystem.model_validate(_system(shape__density="compact", shape__button="square", shape__card="shadow",
                                                    colors__secondary="#123456"))
    t = design.tokens(ds)
    assert t["--gap"] == "16px" and t["--space-unit"] == "6.5px" and t["--btn-radius"] == "0px" == t["--r-pill"]
    assert "color-mix" in t["--card-shadow"] and t["--secondary"] == "#123456"
    assert design.tokens(design.LOOP_DEFAULT)["--secondary"].startswith("#")      # empty secondary is derived
    with pytest.raises(Exception):
        design.DesignSystem.model_validate(_system(shape__card="glass"))


def test_contrast_checks_cover_buttons_links_and_panels():
    low = design.DesignSystem.model_validate(_system(colors__primary="#F5F5F5"))
    warnings = " ".join(design.contrast_warnings(low))
    assert "White text on the primary colour" in warnings and "Primary-coloured links" in warnings
    assert design.contrast_warnings(design.LOOP_DEFAULT) == []


# --- versions ---------------------------------------------------------------------------------------------------

def test_every_save_is_a_version_outputs_can_name_and_admins_restore(native, client):
    slug = f"dsv-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    assert client.get("/api/design-system", headers=_headers(owner)).json()["version"] == 0
    first = client.put("/api/design-system", headers=_headers(owner), json={"system": _system(colors__primary="#D7263D")}).json()
    second = client.put("/api/design-system", headers=_headers(owner), json={"system": _system(colors__primary="#2A9D8F")}).json()
    assert (first["version"], second["version"]) == (1, 2)
    listed = client.get("/api/design-system/versions", headers=_headers(member)).json()
    assert listed["current"] == 2 and [v["version"] for v in listed["versions"]] == [2, 1]
    assert client.post("/api/design-system/versions/1/restore", headers=_headers(member)).status_code == 403
    restored = client.post("/api/design-system/versions/1/restore", headers=_headers(owner)).json()
    assert restored["version"] == 3 and restored["system"]["colors"]["primary"] == "#D7263D" and restored["source"] == "restored-v1"
    reset = client.post("/api/design-system/reset", headers=_headers(owner)).json()
    assert reset["version"] == 4 and reset["source"] == "loop-default"
    assert client.post("/api/design-system/versions/99/restore", headers=_headers(owner)).status_code == 404


# --- fonts ------------------------------------------------------------------------------------------------------

def test_an_uploaded_font_is_embedded_used_and_protected_while_in_use(native, client):
    slug = f"dsf-{uuid.uuid4().hex[:6]}"
    owner = signed_in(slug, "owner")
    ttf = (FONTS / "Nunito-Regular.ttf").read_bytes()
    bad = client.post("/api/design-system/fonts/upload", headers=_headers(owner), data={"family": "Acme Sans"},
                      files={"file": ("a.ttf", _png(), "font/ttf")})
    assert bad.status_code == 422 and "WOFF2" in bad.json()["detail"]
    added = client.post("/api/design-system/fonts/upload", headers=_headers(owner), data={"family": "Acme Sans", "weight": "400"},
                        files={"file": ("acme.ttf", ttf, "font/ttf")}).json()
    fid = added["added"]
    assert fid == "ws-acme-sans" and added["fonts"][0]["label"] == "Acme Sans"
    view = client.get("/api/design-system", headers=_headers(owner)).json()
    assert any(f["id"] == fid and f["own"] for f in view["fonts"])
    system = {**view["system"], "typography": {**view["system"]["typography"], "body": fid}}
    assert client.put("/api/design-system", headers=_headers(owner), json={"system": system}).status_code == 200
    with _inside(slug):
        css = design.css()
        assert '"Acme Sans"' in design.tokens()["--body"] and 'font-family:"Acme Sans"' in css and "font/ttf" in css
        from app.services.gdocs_style import docs_theme

        assert docs_theme()["font"] == "Arial"          # Google Docs cannot show an uploaded font
    assert client.delete(f"/api/design-system/fonts/{fid}", headers=_headers(owner)).status_code == 409
    missing = {**system, "typography": {**system["typography"], "body": "ws-nope"}}
    assert client.put("/api/design-system", headers=_headers(owner), json={"system": missing}).status_code == 422


def test_a_google_font_is_downloaded_once_and_docs_use_its_name(native, client, monkeypatch):
    from app.clients import http
    from app.services import brand_fonts

    css = ("/* cyrillic */\n@font-face { font-family: 'Lato'; font-style: normal; font-weight: 400; src: url(https://fonts.gstatic.com/c.woff2) format('woff2'); }\n"
           "/* latin */\n@font-face { font-family: 'Lato'; font-style: normal; font-weight: 400; src: url(https://fonts.gstatic.com/l4.woff2) format('woff2'); }\n"
           "/* latin */\n@font-face { font-family: 'Lato'; font-style: normal; font-weight: 700; src: url(https://fonts.gstatic.com/l7.woff2) format('woff2'); }\n")
    fetched = []

    class Answer:
        def __init__(self, status, content):
            self.status_code, self.content = status, content

        @property
        def text(self):
            return self.content.decode()

    def fake(url, **kwargs):
        fetched.append(url)
        if "googleapis" in url:
            return Answer(200, css.encode()) if "Lato" in url else Answer(400, b"")
        return Answer(200, b"wOF2" + b"\0" * 64)

    monkeypatch.setattr(http, "fetch_public", fake)
    slug = f"dsg-{uuid.uuid4().hex[:6]}"
    owner = signed_in(slug, "owner")
    added = client.post("/api/design-system/fonts/google", headers=_headers(owner), json={"family": "Lato"}).json()
    assert added["added"] == "ws-lato" and sorted(added["fonts"][0]["weights"]) == ["400", "700"]
    assert not [u for u in fetched if u.endswith("c.woff2")]                       # only the latin files
    missing = client.post("/api/design-system/fonts/google", headers=_headers(owner), json={"family": "Nope Font"})
    assert missing.status_code == 422 and "Google Fonts has no font" in missing.json()["detail"]
    with _inside(slug) as db:
        assert brand_fonts.fonts_out(db)[0]["source"] == "google"
        view = design.out()
        system = design.DesignSystem.model_validate({**view["system"], "typography": {**view["system"]["typography"], "display": "ws-lato"}})
        design.save(db, system, source="custom", actor="test")
        db.commit()
        from app.services.gdocs_style import docs_theme

        assert docs_theme()["heading_font"] == "Lato"
        assert design.video_brand()["fonts"][0]["file"].startswith("brand-fonts/ws-lato-")


# --- logos, templates, previews ----------------------------------------------------------------------------------

def test_icon_and_mark_upload_and_every_page_gets_the_favicon(native, client):
    slug = f"dsi-{uuid.uuid4().hex[:6]}"
    owner = signed_in(slug, "owner")
    assets = client.get("/api/workspace/brand", headers=_headers(owner)).json()["assets"]
    assert {"icon", "mark"} <= set(assets)
    up = client.put("/api/workspace/brand/icon", headers=_headers(owner), files={"file": ("icon.png", _png(), "image/png")})
    assert up.status_code == 200 and up.json()["assets"]["icon"]["uploaded"] is True
    with _inside(slug):
        from app.services.brand import icon_data_uri
        from app.services.marketing_design import prepare_design

        assert icon_data_uri().startswith("data:image/png;base64,")
        page = prepare_design("<html><head></head><body><section class='page'>x</section></body></html>", key="feature_brief")
        assert '<link data-brand-icon rel="icon" href="data:image/png' in page


def test_cover_and_page_templates_are_backgrounds_of_a4_documents_only(native, client):
    slug = f"dst-{uuid.uuid4().hex[:6]}"
    owner = signed_in(slug, "owner")
    for kind in ("template-cover", "template-page"):
        listed = client.post(f"/api/design-system/references/{kind}", headers=_headers(owner), files={"file": ("t.png", _png((80, 113)), "image/png")}).json()
        assert len(listed[kind]) == 1
    again = client.post("/api/design-system/references/template-cover", headers=_headers(owner), files={"file": ("t2.png", _png((80, 113)), "image/png")}).json()
    assert len(again["template-cover"]) == 1 and again["template-cover"][0]["name"] == "t2.png"   # one cover: replaced
    with _inside(slug):
        from app.services.marketing_design import template_css

        css = template_css("feature_brief")
        assert css.count("background-image:url(\"data:image/png") == 2 and ".page:first-of-type" in css
        assert template_css("linkedin_carousel") == "" and template_css(None) == ""


@pytest.mark.parametrize("kind,size", [("onepager", (794, 1123)), ("post", (1080, 1350)), ("slide", (1600, 900))])
def test_previews_show_a_one_pager_a_post_and_a_slide(native, client, kind, size):
    owner = signed_in(f"dsp-{uuid.uuid4().hex[:6]}", "owner")
    system = _system(colors__primary="#2A9D8F", shape__card="shadow")
    out = client.post("/api/design-system/preview", headers=_headers(owner), json={"system": system, "kind": kind}).json()
    assert (out["kind"], out["width"], out["height"]) == (kind, *size)
    assert "#2A9D8F" in out["html"] and "data-design-tokens" in out["html"] and "{{" not in out["html"]


# --- generators ---------------------------------------------------------------------------------------------------

def test_docs_follow_the_type_scale_and_pdfs_the_design_colours(native, client):
    slug = f"dsd-{uuid.uuid4().hex[:6]}"
    signed_in(slug, "owner")
    with _inside(slug) as db:
        from app.services.gdocs_style import docs_theme

        assert docs_theme()["title_size"] == 22                       # the default scale keeps today's sizes
        design.save(db, design.DesignSystem.model_validate(_system(typography__base_size=16, typography__scale=1.333,
                                                                   colors__primary="#2A9D8F")), source="custom", actor="t")
        db.commit()
        theme = docs_theme()
        assert theme["body_size"] == 13 and theme["title_size"] > 22 and theme["accent"] == "2A9D8F"
        from app.services import pdf_notes

        assert pdf_notes._palette()["heading"] == (0x2A, 0x9D, 0x8F)
        out = pdf_notes.write_release_pdf(title="A note", branch="main", sha="abc", body="Background\nText.", branded=False,
                                          dest=Path(design.__file__).parent / ".." / ".." / "tests" / ".pdf-check.pdf")
        try:
            import pymupdf

            fonts = {f[3] for page in pymupdf.open(str(out)) for f in page.get_fonts()}
            assert any("Figtree" in f or "Brand" in f for f in fonts), fonts   # the design system's body font
        finally:
            Path(out).unlink(missing_ok=True)


def test_new_prototypes_start_in_the_saved_design_and_avatars_can_use_the_brand_colour(native, client):
    slug = f"dsk-{uuid.uuid4().hex[:6]}"
    signed_in(slug, "owner")
    kit = (Path(__file__).resolve().parents[2] / "kits" / "starter" / "src" / "index.css").read_text()
    with _inside(slug) as db:
        from app.services.marketing_avatar import _background
        from app.services.prototype_lovable import branded

        assert branded("src/index.css", kit) == kit                   # no saved design: the kit keeps its theme
        design.save(db, design.DesignSystem.model_validate(_system(colors__primary="#2A9D8F", colors__surface="#EEF6F5")),
                    source="custom", actor="t")
        db.commit()
        themed = branded("src/index.css", kit)
        assert "--color-brand: #2A9D8F;" in themed and branded("src/App.tsx", "x") == "x"
        assert _background("brand") == "#EEF6F5" and _background("#000000") == "#000000"


def test_finished_content_names_its_design_version():
    from types import SimpleNamespace

    from app.services.marketing_status import content_inventory

    campaign = SimpleNamespace(id=1, feature_id=7, feature_revision=1, status="completed", assets=[], error="",
                               content={"formats": {"article": {"status": "completed", "design_version": 3}}, "decision": {}})
    inventory = content_inventory(SimpleNamespace(id=7, revision=1, decision={}, status="candidate"), [campaign])
    assert inventory["article"]["design_version"] == 3

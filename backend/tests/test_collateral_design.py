"""The marketing collaterals' design system (services/collateral_design.py, Settings → Design system)."""

import uuid

import pytest

from app.services import collateral_design as design
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def test_loop_default_tokens_and_contrast():
    t = design.tokens(design.LOOP_DEFAULT)
    assert t["--primary-500"] == "#F05A28" and t["--primary-900"] == "#1B1A1F" and t["--display"].startswith('"Figtree"')
    css = design.css(design.LOOP_DEFAULT)
    assert css.count("@font-face") == 1 and "html:root{" in css and "--radius:16px" in css and "--r:8px" in css
    assert design.contrast("#FFFFFF", design.LOOP_DEFAULT.colors.deep) > 10


def test_overrides_win_and_unsafe_values_are_dropped():
    ds = design.LOOP_DEFAULT.model_copy(update={"overrides": {"--primary-500": "#123456", "--x": "url(https://evil)", "bad key": "#000000"}})
    ds = design.DesignSystem.model_validate(ds.model_dump())
    assert ds.overrides == {"--primary-500": "#123456"} and design.tokens(ds)["--primary-500"] == "#123456"


def test_colours_and_fonts_are_validated():
    raw = design.LOOP_DEFAULT.model_dump()
    raw["colors"]["primary"] = "f05"
    assert design.DesignSystem.model_validate(raw).colors.primary == "#FF0055"
    raw["colors"]["primary"] = "orange"
    with pytest.raises(Exception):
        design.DesignSystem.model_validate(raw)
    raw = design.LOOP_DEFAULT.model_dump()
    raw["typography"]["display"] = "comic-sans"
    with pytest.raises(Exception):
        design.DesignSystem.model_validate(raw)
    assert design._closest_font("Helvetica Now Display") == "helvetica" and design._closest_font("Playfair Display") == "instrument_serif"
    assert design._closest_font("Satoshi") == "inter"


def test_a_workspace_keeps_its_own_design_system_and_others_get_loops(monkeypatch):
    """AC-4640: no pack fallback. A company's palette is its workspace's saved data, never code."""
    own = {"name": "Acme", "colors": {"primary": "#2E7D5B", "deep": "#123D2C", "accent": "#F2B84B", "ink": "#1F242E", "muted": "#5B6372",
                                      "surface": "#FFFFFF", "background": "#F8FAFC"},
           "overrides": {"--ds-deep-2": "#0B2A1E"}}
    monkeypatch.setattr(design, "stored", lambda: {"system": own, "source": "custom"})
    ds = design.get()
    assert ds.name == "Acme" and design.source() == "custom"
    t = design.tokens(ds)
    assert t["--primary-500"].lower() == "#2e7d5b" and t["--primary-300"].lower() != "#2e7d5b" and t["--ds-deep-2"] == "#0B2A1E"
    monkeypatch.setattr(design, "stored", lambda: {})
    assert design.get().name == "Loop" and design.source() == "loop-default"


def test_every_onepager_colour_is_a_token():
    import re

    from app.services.marketing_onepager import onepager_html

    html = onepager_html(design.SAMPLE_ONEPAGER)
    assert not re.findall(r"#[0-9A-Fa-f]{6}\b", html.split("<body>")[0].split("<style>")[1])
    assert "var(--primary-900)" in html and "var(--body)" in html
    used = set(re.findall(r"var\((--[a-z0-9-]+)\)", html)) - {"--cols", "--n"}  # layout counters, not tokens
    assert used <= set(design.tokens(design.LOOP_DEFAULT)), used - set(design.tokens(design.LOOP_DEFAULT))


def test_ai_draft_from_a_brand_guide(monkeypatch):
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Acme brand guide. Primary colour Acme Red #D7263D. Typeface: Poppins.", color=(0.84, 0.15, 0.24))
    page.draw_rect(fitz.Rect(72, 100, 200, 160), color=(0.84, 0.15, 0.24), fill=(0.84, 0.15, 0.24))
    data = doc.tobytes()
    seen = {}

    def reply(surface, system, payload, **kwargs):
        seen.update(payload=payload, images=kwargs.get("images"))
        return {"name": "Acme", "colors": {"primary": "#D7263D", "deep": "#3A0A12", "accent": "#F2C14E", "ink": "#111111",
                                           "muted": "#666666", "surface": "#FFF4F5", "background": "#FFFFFF"},
                "typography": {"display": "Poppins", "body": "inter", "heading_weight": 800}, "shape": {"radius": 16},
                "voice": {"tone": "Warm and direct.", "do": ["Say it plainly"], "dont": []}, "fonts_named": ["Poppins"]}
    monkeypatch.setattr("app.clients.llm.chat_json", reply)
    draft = design.draft_from_pdf(data, "acme.pdf")
    assert draft["system"]["colors"]["primary"] == "#D7263D" and draft["system"]["typography"]["display"] == "nunito"
    assert draft["fonts_named"] == ["Poppins"] and any(c.startswith(("#D6", "#D7")) for c in draft["colors_found"])
    assert "Acme Red" in seen["payload"]["text"] and seen["images"] and seen["images"][0]["mime"] == "image/png"
    with pytest.raises(ValueError, match="PDF"):
        design.draft_from_pdf(b"not a pdf")


def test_settings_routes_save_reset_and_permissions(native, client, monkeypatch, ai_ready):
    slug = f"ds-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    view = client.get("/api/design-system", headers=_headers(member)).json()
    assert view["source"] == "loop-default" and view["can_edit"] is False and view["system"]["name"] == "Loop"
    system = {**view["system"], "name": "Acme", "colors": {**view["system"]["colors"], "primary": "#D7263D"}}
    assert client.put("/api/design-system", headers=_headers(member), json={"system": system}).status_code == 403
    saved = client.put("/api/design-system", headers=_headers(owner), json={"system": system, "source": "ai", "file_name": "acme.pdf"}).json()
    assert saved["source"] == "ai" and saved["system"]["colors"]["primary"] == "#D7263D" and saved["file_name"] == "acme.pdf"
    assert client.get("/api/design-system", headers=_headers(member)).json()["scale"]["500"] == "#D7263D"
    preview = client.post("/api/design-system/preview", headers=_headers(member), json={}).json()["html"]
    assert "#D7263D" in preview and "data-design-tokens" in preview
    bad = {**system, "colors": {**system["colors"], "ink": "black"}}
    assert client.put("/api/design-system", headers=_headers(owner), json={"system": bad}).status_code == 422
    assert client.post("/api/design-system/reset", headers=_headers(owner)).json()["source"] == "loop-default"
    assert client.post("/api/design-system/import", headers=_headers(member), files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}).status_code == 403
    assert client.post("/api/design-system/import", headers=_headers(owner), files={"file": ("a.txt", b"hello", "text/plain")}).status_code == 422


def test_a_saved_design_systems_voice_reaches_the_content_rules():
    from app.services.content_rules import brand_lines

    saved = {"collateral_design": {"system": {"voice": {"tone": "Warm and direct.", "do": ["Say it plainly"], "dont": ["Jargon"]}}}}
    lines = brand_lines(saved)
    assert "Design system voice: Warm and direct." in lines and "Do: Say it plainly." in lines and "Don't: Jargon." in lines
    assert not [l for l in brand_lines({}) if l.startswith("Design system")]  # the Loop default changes no writing


def test_films_get_the_design_systems_font_files(monkeypatch):
    from app.services.marketing_video import design_font_files

    monkeypatch.setattr(design, "get", lambda: design.LOOP_DEFAULT)
    assert [name for _, name in design_font_files()] == ["Figtree-Variable.ttf"]
    nunito = design.LOOP_DEFAULT.model_copy(update={"typography": design.Typography(display="nunito", body="helvetica")})
    monkeypatch.setattr(design, "get", lambda: nunito)
    assert [name for _, name in design_font_files()] == ["Nunito-Regular.ttf", "Nunito-Bold.ttf"]  # the system font has no file


def test_a_guides_exact_shades_flow_into_every_token():
    raw = {"name": "Acme", "colors": {"primary": "#1A62F2", "deep": "#0A2E7A", "accent": "#5FE6EB", "ink": "#050505",
                                         "muted": "#6A6A6A", "surface": "#EEF4FF"},
           "typography": {"display": "Helvetica Now Display", "body": "inter", "display_family": "Helvetica Now Display"},
           "shape": {"radius": 20}, "voice": {"keywords": ["Precision", "Signal flow"]}, "notes": ["Line height +15-20%", "Gradient dark"],
           "exact": {"primary_scale": {"700": "#144ECF", "450": "#123456"}, "neutral_scale": {"500": "#151515"},
                     "accents": ["#1580EB", "#FCED02", "nope"], "info": "#1580EB", "border": "#151515",
                     "gradient_dark": ["#1A62F2", "#151515"]}}
    ds = design._coerce(raw)
    t = design.tokens(ds)
    assert ds.typography.display == "helvetica" and t["--display"].startswith('"Helvetica Now Display", "Helvetica Neue"')
    assert t["--primary-700"] == "#144ECF" and "--primary-450" not in t
    assert t["--ds-ink-2"] == "var(--neutral-500)" and t["--neutral-500"] == "#151515" and "var(--primary-700)" in t["--glow-panel"]
    assert t["--accent-1"] == "#1580EB" and t["--accent-yellow"] == "#FCED02" and t["--info"] == "#1580EB"
    assert t["--hairline-strong"] != "#151515"  # a guide's dark UI border never becomes the documents' light hairline
    assert t["--radius"] == "20px" and t["--r"] == "10px"  # slides use the guide's card radius, A4 documents half
    assert ds.notes == "Line height +15-20%\nGradient dark" and ds.voice.keywords == ["Precision", "Signal flow"]

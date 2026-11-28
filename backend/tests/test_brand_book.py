"""Create with AI → an extensive design system ("brand book") from a guide, images, a website and notes
(services/brand_book.py, Settings → Design system)."""

import io
import uuid
import json
import zipfile

import pytest

from app.services import brand_book as bb
from app.services import collateral_design as design
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def _png(color=(26, 98, 242), size=(64, 64)) -> bytes:
    from PIL import Image

    img = Image.new("RGB", size, (255, 255, 255))
    img.paste(Image.new("RGB", (size[0] // 2, size[1]), color), (0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect fill="#0A2E7A" width="10" height="10"/><circle fill="#5FE6EB" r="3"/></svg>'


def _book_answer(payload):
    """What a model returns for the expansion: every outline entry, the first of each group stated by the guide."""
    return {"sections": [{"id": s["id"], "title": s["title"], "groups": [
        {"id": g["id"], "title": g["title"], "entries": [{"label": label, "value": f"{label} for this brand", "source": "guide" if i == 0 else "inferred"}
                                                         for i, label in enumerate(g["entries"])]} for g in s["groups"]]} for s in payload["outline"]],
        "motion_principles": ["Move with purpose", "Settle quickly"]}


def _extract_answer():
    raw = design.LOOP_DEFAULT.model_dump()
    return {"name": "Acme", **{k: raw[k] for k in ("colors", "typography", "shape", "voice")}, "notes": "Keep clear space around the logo.",
            "fonts_named": ["Satoshi"], "exact": {"primary_scale": {"500": "#F05A28", "900": "#3A1206"}},
            "facts": {"positioning": ["Acme helps support teams answer faster."], "voice": ["Plain, warm, direct."]}}


def test_inputs_are_read_and_checked(monkeypatch):
    with pytest.raises(ValueError, match="Add a brand guide"):
        bb.gather([], "", "")
    with pytest.raises(ValueError, match="at most 8"):
        bb.gather([("a.png", _png())] * 9)
    with pytest.raises(ValueError, match="upload a PDF or an image"):
        bb.gather([("notes.txt", b"hello")])
    html = ('<html><head><title>Acme</title><meta name="description" content="Support, faster.">'
            '<style>body{font-family:"Satoshi",sans-serif;color:#1A62F2} .b{background:rgb(10,46,122)}</style></head>'
            '<body><h1>Answer every customer</h1><script>var x="#FF0000"</script></body></html>')

    class Page:
        status_code, text = 200, html

        def raise_for_status(self):
            return None

    monkeypatch.setattr("app.clients.http.fetch_public", lambda url, **kw: Page())
    got = bb.gather([("logo.svg", SVG), ("hero.png", _png())], "https://acme.example", "We sell to support leads.")
    assert {d["kind"] for d in got.described} == {"image", "url", "notes"}
    assert "#1A62F2" in got.colors and "#0A2E7A" in got.colors and "#5FE6EB" in got.colors
    assert got.fonts == ["Satoshi"] and "Answer every customer" in got.text and "Support, faster." in got.text
    assert "var x" not in got.text and len(got.images) == 1  # scripts are dropped; SVGs give colours, rasters an image


def test_foundations_are_calculated_and_accessible():
    f = bb.foundations(design.LOOP_DEFAULT, {"primary_scale": {"500": "#F05A28", "900": "#3A1206"}})
    assert list(f["palettes"]["primary"]) == list(bb.STEPS) and f["palettes"]["primary"]["900"] == "#3A1206"
    assert f["source"]["palettes"] == "guide" and f["source"]["semantic"] == "computed"
    light, dark = f["semantic"]["light"], f["semantic"]["dark"]
    assert design.contrast(dark["text"], dark["background"]) >= 4.5 and design.contrast(dark["primary"], dark["background"]) >= 4.5
    assert design.contrast(light["on_primary"], light["primary"]) >= 3
    cats = f["dataviz"]["categorical"]
    assert len(cats) >= 6 and len(set(cats)) == len(cats)
    assert all(x["size"] >= 32 for x in f["type_scale"] if "1080p" in x["role"])
    assert {x["fg"] for x in f["contrast"]} >= {"light.text", "dark.text", "white"}


def test_a_full_brand_book_is_built_and_marks_what_was_suggested(monkeypatch):
    calls = []

    def model(surface, system, payload, **kw):
        calls.append(system[:40])
        return _book_answer(payload) if "outline" in payload else _extract_answer()

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    draft = bb.build([("guide.png", _png())], notes="Plain and warm.")
    book = bb.BrandBook.model_validate(draft["brand_book"])
    assert [s.id for s in book.sections] == ["brand", "components", "patterns"] and len(calls) == 2
    entries = [e for s in book.sections for g in s.groups for e in g.entries]
    assert len(entries) == sum(len(g[2]) for _, (_, groups) in bb.OUTLINE.items() for g in groups)
    assert {e.source for e in entries} == {"guide", "inferred"}
    assert book.foundations["motion"]["principles"] == ["Move with purpose", "Settle quickly"]
    assert draft["system"]["name"] == "Acme" and draft["facts"]["voice"] == ["Plain, warm, direct."]


def test_an_incomplete_expansion_is_sent_back(monkeypatch):
    answers = []

    def model(surface, system, payload, **kw):
        if "outline" not in payload:
            return _extract_answer()
        answers.append(payload.get("repair"))
        full = _book_answer(payload)
        return {"sections": full["sections"][:1]} if len(answers) == 1 else full

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    bb.build([], notes="Plain.")
    assert answers[0] == "" and "missing sections" in answers[1]


def test_the_brand_book_is_saved_used_and_exported(native, client, monkeypatch, ai_ready):
    owner = signed_in(f"bb-{uuid.uuid4().hex[:6]}", "owner")
    monkeypatch.setattr("app.clients.llm.chat_json", lambda surface, system, payload, **kw: _book_answer(payload) if "outline" in payload else _extract_answer())
    draft = client.post("/api/design-system/import", headers=_headers(owner), files=[("files", ("logo.svg", SVG, "image/svg+xml"))],
                        data={"notes": "Plain and warm."}).json()
    assert draft["brand_book"]["sections"] and draft["brand_book_meta"]["inputs"][0]["kind"] == "image"
    assert client.get("/api/design-system", headers=_headers(owner)).json()["brand_book"] is None  # a draft is not saved
    saved = client.put("/api/design-system", headers=_headers(owner), json={"system": draft["system"], "source": "ai",
                                                                           "brand_book": draft["brand_book"], "brand_book_meta": draft["brand_book_meta"]}).json()
    assert saved["brand_book"]["sections"][0]["id"] == "brand"
    # saving the compact system again keeps the brand book
    again = client.put("/api/design-system", headers=_headers(owner), json={"system": draft["system"], "source": "custom"}).json()
    assert again["brand_book"] == saved["brand_book"]
    removed = client.put("/api/design-system", headers=_headers(owner), json={"system": draft["system"], "brand_book": None}).json()
    assert removed["brand_book"] is None and removed["brand_book_meta"] is None
    client.put("/api/design-system", headers=_headers(owner), json={"system": draft["system"], "brand_book": draft["brand_book"]})
    css = client.get("/api/design-system/export?format=css", headers=_headers(owner)).text
    assert "--chart-1:" in css and "--dark-background:" in css
    archive = zipfile.ZipFile(io.BytesIO(client.get("/api/design-system/export?format=markdown", headers=_headers(owner)).content))
    assert {"brand.md", "foundations.md", "components.md", "patterns.md", "tokens.json", "tokens.css"} <= set(archive.namelist())
    assert "_(suggested)_" in archive.read("brand.md").decode() and "| Role | Font |" in archive.read("foundations.md").decode()
    regen = client.post("/api/design-system/brand-book/regenerate", headers=_headers(owner), json={"section": "patterns", "instructions": "More playful."}).json()
    assert regen["section"]["id"] == "patterns"
    assert client.post("/api/design-system/brand-book/regenerate", headers=_headers(owner), json={"section": "foundations"}).json()["foundations"]["palettes"]


def test_the_brand_book_reaches_content_voice_and_films():
    book = {"sections": [{"id": "brand", "title": "Brand", "groups": [
        {"id": "voice", "title": "Voice", "entries": [{"label": "Principles", "value": ["Plain", "Warm"], "source": "guide"},
                                                     {"label": "Words we avoid", "value": "synergy", "source": "inferred"}]},
        {"id": "personality", "title": "Personality", "entries": [{"label": "Traits", "value": "Calm, exact", "source": "inferred"}]}]}],
        "foundations": {"dataviz": {"categorical": ["#111111", "#222222"]}, "motion": {"principles": ["Settle quickly"]},
                        "elevation": [{"name": "raised", "shadow": "0 1px 2px #0002"}]}}
    assert bb.voice_lines(book) == ["Voice principles: Plain; Warm", "Words we avoid: synergy"]
    film = bb.film_brief(book)
    assert film["personality"] == "Calm, exact" and film["motion"] == "Settle quickly" and film["dataviz_palette"] == ["#111111", "#222222"]
    assert bb.css_tokens(book) == {"--chart-1": "#111111", "--chart-2": "#222222", "--shadow-raised": "0 1px 2px #0002"}
    assert bb.voice_lines(None) == [] and bb.film_brief(None) == {}


def test_a_guide_s_own_chart_colours_are_kept_in_order():
    f = bb.foundations(design.LOOP_DEFAULT, {"dataviz": ["#1A62F2", "#179765", "#D79628", "#D74840", "#979FAB"]})
    assert f["dataviz"]["categorical"] == ["#1A62F2", "#179765", "#D79628", "#D74840", "#979FAB"] and f["source"]["dataviz"] == "guide"
    assert bb.foundations(design.LOOP_DEFAULT, {"dataviz": ["#111111"]})["source"]["dataviz"] == "computed"

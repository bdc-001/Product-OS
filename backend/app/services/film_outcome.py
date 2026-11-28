"""An illustrative outcome screen for a launch film, when none of a feature's screens shows the outcome for the buyer.

A film proves the feature on its outcome (the answer arriving, the result). When nobody has uploaded or captured that
screen, the film model writes only the content of a realistic one: which assistant or surface shows it, the buyer's
question (taken from the product's own screens or brief when they suggest one), and the answer with example data. Our
own fixed template draws it (`TEMPLATE`, values escaped, no model-written HTML) through the isolated page renderer, and it
is kept with the feature as an outcome screen marked illustrative, with a visible "Example" tag on the screen itself, so
the film never passes example data off as a real capture. No product or company is named in this code.
"""
from __future__ import annotations

import html
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

OUTCOME_PROMPT = """You design the content of ONE realistic screen that shows the outcome of a product feature for its buyer,
for a launch film, because no real screenshot of that outcome exists. You get the feature brief, the PMM decision, the
product, and the feature's existing screens (their captions; the images are attached).
- `surface`: where the buyer sees the outcome: the name of the assistant or app the feature works in (as the brief or
  screens name it), or the product itself.
- `question`: what the buyer asks or does. When a screen or the brief suggests a question or prompt, use it word for
  word.
- `tool_note`: one short line showing the product doing the work (for an assistant: which of the product's data it read);
  name only data the answer actually shows.
- `answer`: the answer as the surface would show it: 1-2 short sentences, then optionally a small table (2-4 columns,
  2-5 rows) and one closing sentence. Use the buyer's real vocabulary and plausible example values (names, counts,
  rates) that fit the market; they are shown with an "Example" tag, so keep them plausible, not impressive, and
  consistent (every rate matches its counts). `answer_outro`: one short sentence that restates the answer or offers the
  next question; never analysis, advice or a capability the brief does not describe.
- Never invent a capability the brief does not describe.
Return JSON {"surface": "...", "question": "...", "tool_note": "...", "answer_intro": "...",
"table": {"columns": [...], "rows": [[...]]} or null, "answer_outro": "...", "caption": "<what the screen shows, short>"}."""

TEMPLATE = """<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1600px;height:1000px;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Helvetica,Arial,sans-serif;background:#f7f7f5;color:#1f1f1f;display:flex}}
.side{{width:260px;background:#efeeea;border-right:1px solid #e3e1db;padding:22px 16px;display:flex;flex-direction:column;gap:10px}}
.side .brand{{font-weight:650;font-size:17px;color:#3a3a37;margin-bottom:14px}}
.side .item{{height:12px;border-radius:6px;background:#dddad3}}
.side .item.w2{{width:70%}} .side .item.w3{{width:55%}}
.main{{flex:1;display:flex;flex-direction:column}}
.top{{height:58px;border-bottom:1px solid #e6e4de;display:flex;align-items:center;padding:0 28px;font-size:15px;color:#55534e;gap:10px}}
.top b{{color:#1f1f1f;font-weight:600}}
.example{{margin-left:auto;font-size:13px;font-weight:600;color:#6b5a1e;background:#f6edcc;border:1px solid #e8d99c;border-radius:999px;padding:4px 12px}}
.chat{{flex:1;padding:36px 120px 0;display:flex;flex-direction:column;gap:26px;overflow:hidden}}
.user{{align-self:flex-end;max-width:760px;background:#e9e7e1;border-radius:18px;padding:14px 20px;font-size:19px;line-height:1.45}}
.bot{{max-width:980px;font-size:19px;line-height:1.55;display:flex;flex-direction:column;gap:14px}}
.tool{{display:inline-flex;align-items:center;gap:8px;font-size:14px;color:#5d5b55;background:#fff;border:1px solid #e3e1db;border-radius:10px;padding:7px 12px;align-self:flex-start}}
.tool i{{width:8px;height:8px;border-radius:50%;background:#3fa36b;display:inline-block}}
.data{{position:relative;align-self:flex-start}}
.data .tag{{position:absolute;top:-12px;right:-12px;font-size:12px;font-weight:600;color:#6b5a1e;background:#f6edcc;border:1px solid #e8d99c;border-radius:999px;padding:3px 10px}}
table{{border-collapse:collapse;font-size:17px;background:#fff;border:1px solid #e3e1db;border-radius:10px;overflow:hidden}}
th{{text-align:left;font-weight:600;color:#55534e;background:#f3f2ee;padding:10px 16px;border-bottom:1px solid #e3e1db}}
td{{padding:10px 16px;border-bottom:1px solid #efeee9}}
.input{{margin:26px 120px 30px;height:58px;border:1px solid #dcd9d2;border-radius:16px;background:#fff;display:flex;align-items:center;padding:0 20px;color:#9a978f;font-size:17px}}
</style></head><body>
<div class="side"><div class="brand">{surface}</div><div class="item"></div><div class="item w2"></div><div class="item w3"></div><div class="item w2"></div></div>
<div class="main"><div class="top"><b>{surface}</b><span class="example">Example</span></div>
<div class="chat"><div class="user">{question}</div>
<div class="bot"><span class="tool"><i></i>{tool_note}</span><div>{intro}</div>{table}<div>{outro}</div></div></div>
<div class="input">Reply to {surface}…</div></div></body></html>"""


def _table(table: dict | None) -> str:
    if not isinstance(table, dict) or not table.get("columns") or not table.get("rows"):
        return ""
    head = "".join(f"<th>{html.escape(str(c))[:40]}</th>" for c in table["columns"][:4])
    rows = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))[:40]}</td>" for v in row[:4]) + "</tr>" for row in table["rows"][:5] if isinstance(row, list))
    return f'<div class="data"><table><tr>{head}</tr>{rows}</table><span class="tag">Example data</span></div>'


def page_html(content: dict) -> str:
    """The screen's page from its content: the fixed template, every value escaped and capped."""
    esc = lambda key, n: html.escape(str(content.get(key) or "")[:n])  # noqa: E731
    return TEMPLATE.format(surface=esc("surface", 40) or "Assistant", question=esc("question", 300), tool_note=esc("tool_note", 120),
                           intro=esc("answer_intro", 400), table=_table(content.get("table")), outro=esc("answer_outro", 300))


def render(content: dict, dest: Path) -> Path:
    """Draw the screen (isolated page: no scripts, no network)."""
    from app.services.artifact_pdf import html_to_png

    return html_to_png(page_html(content), dest, width=1600, height=1000)


def make(brief: dict, decision: dict, screens: list[dict], *, model=None) -> dict | None:
    """Write, draw and keep an illustrative outcome screen for the feature; its screen entry (outcome, illustrative), or
    None when it could not be made."""
    from app.services import feature_screens
    from app.services.film_studio import SURFACE, _profile, film_brief_payload, product_payload

    feature_id = feature_screens._feature_id((brief or {}).get("id"))
    if not feature_id:
        return None
    if model is None:
        from app.clients.llm import chat_json as model
    from app.services.film_studio import _image_block, screen_file

    payload = {"brief": film_brief_payload(brief), "manager": decision, "product": product_payload(_profile()),
               "screens": [{"id": s["id"], "caption": s.get("caption", "")} for s in screens]}
    images = [b for b in (_image_block(p, f"screen {sid}") for sid, p in ((s["id"], screen_file(s["id"])) for s in screens[:5]) if p) if b]
    try:
        content = model(SURFACE, OUTCOME_PROMPT, payload, max_chars=len(json.dumps(payload, default=str)) + 3000, timeout=300, images=images or None) or {}
        if not str(content.get("question") or "").strip() or not str(content.get("answer_intro") or "").strip():
            raise ValueError("the outcome screen came back without a question or an answer")
        folder = feature_screens.folder(feature_id)
        png = render(content, folder / "illustrative-outcome.png")
        caption = ("Illustrative outcome (example data): " + str(content.get("caption") or content.get("surface") or ""))[:200]
        added = feature_screens.add(feature_id, png.read_bytes(), caption=caption, uploaded_by="Illustrative outcome",
                                    prompt=str(content.get("question") or ""))  # the product's own question, for the story's proof
        png.unlink(missing_ok=True)
        feature_screens.update_caption(feature_id, added["id"], outcome=True)
        log.info("illustrative outcome screen made for feature %s", feature_id)
        return {"id": feature_screens.screen_id(feature_id, added["id"]), "caption": caption, "section": "", "outcome": True, "illustrative": True,
                "prompt": str(content.get("question") or "")}
    except Exception:
        log.exception("the illustrative outcome screen for feature %s could not be made", feature_id)
        return None

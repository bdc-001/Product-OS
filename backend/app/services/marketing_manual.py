"""Brand styling for campaign Google Docs: the workspace's Design system (gdocs_style.docs_theme)."""


def apply_doc_theme(doc_id: str) -> None:
    """Pin every named style and text run to the workspace's Doc theme after HTML-to-Docs conversion."""
    from app.services.gdocs import _docs, _docs_batch
    from app.services.gdocs_style import docs_theme, named_style_request, font_family, pt, rgb_color

    t = docs_theme()
    body, head = t["font"], t["heading_font"]

    docs = _docs()
    docs.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": [
            named_style_request("NORMAL_TEXT", size=11, bold=False, fg=t["ink"], space_below=8, family=body),
            named_style_request("TITLE", size=22, bold=True, fg=t["accent_dark"], space_below=10, family=head),
            named_style_request("SUBTITLE", size=11, bold=False, fg=t["muted"], space_below=8, family=body),
            named_style_request("HEADING_1", size=14, bold=True, fg=t["accent_dark"], space_below=10, family=head),
            named_style_request("HEADING_2", size=12, bold=True, fg=t["accent"], space_below=6, family=head),
            named_style_request("HEADING_3", size=12, bold=True, fg=t["accent_dark"], space_below=4, family=head),
        ]},
    ).execute()
    doc = docs.documents().get(documentId=doc_id).execute()
    body_content = (doc.get("body") or {}).get("content") or [{"endIndex": 2}]
    end = int(body_content[-1].get("endIndex") or 2)
    if end > 2:
        _docs_batch(doc_id, [{
            "updateTextStyle": {
                "range": {"startIndex": 1, "endIndex": end - 1},
                "textStyle": {"weightedFontFamily": font_family(False, body)},
                "fields": "weightedFontFamily",
            }
        }])
    requests = []
    heading_types = {"TITLE", "HEADING_1", "HEADING_2", "HEADING_3"}
    for element in (doc.get("body") or {}).get("content") or []:
        paragraph = element.get("paragraph")
        if not paragraph:
            continue
        named = (paragraph.get("paragraphStyle") or {}).get("namedStyleType")
        if named not in heading_types:
            continue
        start = int(element.get("startIndex") or 1)
        end_index = int(element.get("endIndex") or start)
        size = 22 if named == "TITLE" else 14 if named == "HEADING_1" else 12
        fg = t["accent"] if named == "HEADING_2" else t["accent_dark"]
        requests.append({
            "updateTextStyle": {
                "range": {"startIndex": start, "endIndex": max(start + 1, end_index - 1)},
                "textStyle": {
                    "bold": True,
                    "fontSize": pt(size),
                    "foregroundColor": rgb_color(fg),
                    "weightedFontFamily": font_family(True, head),
                },
                "fields": "bold,fontSize,foregroundColor,weightedFontFamily",
            }
        })
    if requests:
        _docs_batch(doc_id, requests)

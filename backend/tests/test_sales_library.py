"""Sales content library and product knowledge (docs/sales-deal-desk-plan.md, phase 5): folders, uploads checked by
their bytes, approval and sharing rules, customer-safe downloads, collateral filing, and the Drive index (crawl,
readers, versions, removal only after a clean crawl, search). Google is faked."""

import io
import uuid

import pytest

from app.database import SessionLocal
from app.models import SalesKnowledgeChunk, SalesKnowledgeFile
from app.services import sales_collateral, sales_knowledge as kn
from app.workspaces import in_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


@pytest.fixture
def team(native, client):
    slug = f"lib-{uuid.uuid4().hex[:6]}"
    return {role: signed_in(slug, role, name=role.title() + " Person") for role in ("owner", "admin", "member")}


def _h(who):
    return _headers(who)


def _in(who, fn, *args, **kwargs):
    db = SessionLocal()
    try:
        with in_workspace(db, who.workspace_id, user_id=who.user_id, user_email=who.email):
            return fn(db, *args, **kwargs)
    finally:
        db.close()


def _pdf(text: str) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(text=text)
    return bytes(pdf.output())


def test_files_need_approval_external_sharing_and_a_review_date(team, client):
    member, admin = team["member"], team["admin"]
    root = client.get("/api/sales/library", headers=_h(member)).json()
    shared = next(f for f in root["folders"] if f["kind"] == "shared")
    assert client.post(f"/api/sales/library/folders/{shared['id']}/files", headers=_h(member), files={"file": ("x.exe", b"MZ")}).status_code == 422
    assert "not a PDF" in client.post(f"/api/sales/library/folders/{shared['id']}/files", headers=_h(member), files={"file": ("x.pdf", b"hello")}).json()["detail"]
    up = client.post(f"/api/sales/library/folders/{shared['id']}/files", headers=_h(member),
                     files={"file": ("Case study.pdf", _pdf("Bank X cut audit time"))}, data={"title": "Case study"}).json()
    assert up["status"] == "draft" and up["sharing"] == "internal" and "not approved" in up["shareable_problem"]
    # Members cannot approve; admins can, and external sharing needs a review date.
    assert client.patch(f"/api/sales/library/files/{up['id']}", headers=_h(member), json={"status": "approved", "version": 1}).status_code == 403
    no_date = client.patch(f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={"status": "approved", "sharing": "external", "version": 1})
    assert no_date.status_code == 422
    ok = client.patch(f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={"status": "approved", "sharing": "external", "review_date": "2099-01-01", "version": 1}).json()
    assert ok["shareable_problem"] == ""
    # Replacing the file takes the approval back.
    replaced = client.post(f"/api/sales/library/files/{up['id']}/replace", headers=_h(member), files={"file": ("v2.pdf", _pdf("v2"))}).json()
    assert replaced["status"] == "draft" and replaced["version"] == 2
    download = client.get(f"/api/sales/library/files/{up['id']}/download", headers=_h(member))
    assert download.status_code == 200 and download.headers["cache-control"] == "private, no-store"
    assert "Case%20study.pdf" in download.headers["content-disposition"]  # company-free shared file: its title
    assert client.request("DELETE", f"/api/sales/library/files/{up['id']}", headers=_h(member), json={"confirmation": "DELETE", "version": 2}).status_code == 403
    assert client.request("DELETE", f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={}).status_code == 422
    assert client.request("DELETE", f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={"confirmation": "DELETE", "title": "Wrong", "version": 2}).status_code == 422
    # The version the admin saw: a file replaced meanwhile is not deleted.
    assert client.request("DELETE", f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={"confirmation": "DELETE", "title": "Case study", "version": 1}).status_code == 409
    assert client.request("DELETE", f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={"confirmation": "DELETE", "title": "Case study", "version": 2}).json()["deleted"]


def test_folders_nest_and_only_empty_custom_folders_go(team, client):
    member, admin = team["member"], team["admin"]
    shared = next(f for f in client.get("/api/sales/library", headers=_h(member)).json()["folders"] if f["kind"] == "shared")
    child = client.post("/api/sales/library/folders", headers=_h(member), json={"name": "Case studies", "parent_id": shared["id"]}).json()
    assert client.post("/api/sales/library/folders", headers=_h(member), json={"name": "Case studies", "parent_id": shared["id"]}).status_code == 422
    inside = client.get(f"/api/sales/library?folder_id={child['id']}", headers=_h(member)).json()
    assert [p["name"] for p in inside["path"]] == ["Shared sales content", "Case studies"]
    client.post(f"/api/sales/library/folders/{child['id']}/files", headers=_h(member), files={"file": ("n.md", b"# Notes")})
    assert client.delete(f"/api/sales/library/folders/{child['id']}", headers=_h(admin)).status_code == 409
    assert client.delete(f"/api/sales/library/folders/{shared['id']}", headers=_h(admin)).status_code == 409


def test_collateral_html_is_escaped_and_uses_design_tokens():
    html = sales_collateral.to_html("Pilot <plan>", "# Scope\n- **Fast** audits\n<script>alert(1)</script>", logo="")
    assert "<script>" not in html and "&lt;script&gt;" in html and "<strong>Fast</strong>" in html
    assert "var(--primary-700)" in html and "var(--display)" in html
    assert "<img" not in html  # no logo uploaded: no logo, never a placeholder


def test_collateral_shows_the_uploaded_logo_as_a_data_uri(monkeypatch, tmp_path):
    from app.services import brand

    logo = tmp_path / "logo-light.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\nlogo")
    monkeypatch.setattr(brand, "brand_asset", lambda stem: logo if stem == "logo-light" else None)
    html = sales_collateral.to_html("Pilot plan", "Body")
    assert '<header class="brand"><img src="data:image/png;base64,' in html
    monkeypatch.setattr(brand, "brand_asset", lambda stem: None)
    assert "<img" not in sales_collateral.to_html("Pilot plan", "Body")
    assert "<img" not in sales_collateral.to_html("Pilot plan", "Body", logo="https://example.com/x.png")  # data: only


def test_library_lists_sort_search_folders_and_show_deal_and_uploader(team, client):
    member, admin = team["member"], team["admin"]
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "Collections audit"}).json()
    folder = client.get(f"/api/sales/deals/{deal['id']}/library", headers=_h(member)).json()["folder"]
    for name in ("Beta.pdf", "Alpha.pdf"):
        client.post(f"/api/sales/library/folders/{folder['id']}/files", headers=_h(member), files={"file": (name, _pdf(name))})
    by_name = client.get(f"/api/sales/library?folder_id={folder['id']}&sort=name", headers=_h(member)).json()["files"]
    assert [f["title"] for f in by_name] == ["Alpha", "Beta"]
    newest = client.get(f"/api/sales/library?folder_id={folder['id']}&sort=created", headers=_h(member)).json()["files"]
    assert [f["title"] for f in newest] == ["Alpha", "Beta"] and newest[0]["created_at"]
    assert client.get("/api/sales/library?sort=size", headers=_h(member)).status_code == 422
    row = by_name[0]
    assert row["deal_name"] and row["uploaded_by"] == "Member Person"
    # Search finds folders by name too.
    found = client.get("/api/sales/library?q=collections", headers=_h(member)).json()
    assert [f["id"] for f in found["folders"]] == [folder["id"]] and found["files"] == []
    # The download name carries the company and the use case.
    download = client.get(f"/api/sales/library/files/{row['id']}/download", headers=_h(member))
    assert "Acme%20Bank%20-%20Collections%20audit%20-%20Alpha.pdf" in download.headers["content-disposition"]
    # Moving a file to another folder (the page's Move action).
    shared = next(f for f in client.get("/api/sales/library", headers=_h(member)).json()["folders"] if f["kind"] == "shared")
    moved = client.patch(f"/api/sales/library/files/{row['id']}", headers=_h(member), json={"folder_id": shared["id"], "version": 1}).json()
    assert moved["folder_id"] == shared["id"] and moved["deal_id"] is None and moved["deal_name"] == ""


class FakeDrive:
    """files().get/list/export; downloads are faked through sales_knowledge._download."""

    def __init__(self, tree: dict, items: dict):
        self.tree, self.items, self.exports = tree, items, []

    def files(self):
        return self

    def get(self, fileId, **kwargs):
        return _Call(lambda: self.items[fileId])

    def list(self, q, **kwargs):
        parent = q.split("'")[1]
        return _Call(lambda: {"files": [self.items[c] for c in self.tree.get(parent, [])]})

    def export(self, fileId, mimeType):
        self.exports.append(fileId)
        return _Call(lambda: f"Text of {self.items[fileId]['name']}: collections audit compliance".encode())


class _Call:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


def test_the_drive_index_reads_changes_only_and_removes_after_a_clean_crawl(team, client, monkeypatch):
    admin, member = team["admin"], team["member"]
    items = {
        "ROOTFOLDER0001": {"id": "ROOTFOLDER0001", "name": "Content repo", "mimeType": kn.FOLDER},
        "DOC00000000001": {"id": "DOC00000000001", "name": "Audit features", "mimeType": kn.GDOC, "version": "1"},
        "PDF00000000001": {"id": "PDF00000000001", "name": "Customer story.pdf", "mimeType": kn.PDF, "version": "1", "size": "100"},
        "ZIP00000000001": {"id": "ZIP00000000001", "name": "archive.zip", "mimeType": "application/zip", "version": "1"},
    }
    tree = {"ROOTFOLDER0001": ["DOC00000000001", "PDF00000000001", "ZIP00000000001"]}
    drive = FakeDrive(tree, items)
    monkeypatch.setattr(kn, "configured", lambda: True)
    monkeypatch.setattr(kn, "_drive", lambda: drive)
    monkeypatch.setattr(kn, "_download", lambda d, fid: _pdf("Customer story: audit time down 40 percent"))
    assert client.post("/api/sales/knowledge/roots", headers=_h(member), json={"link": "https://drive.google.com/drive/folders/ROOTFOLDER0001"}).status_code == 403
    added = client.post("/api/sales/knowledge/roots", headers=_h(admin), json={"link": "https://drive.google.com/drive/folders/ROOTFOLDER0001", "category": "product_features"})
    assert added.status_code == 200, added.text
    first = _in(admin, kn.refresh, drive=drive)
    assert first["indexed"] == 2 and first["unsupported"] == 1, first
    second = _in(admin, kn.refresh, drive=drive)
    assert second["unchanged"] == 2 and drive.exports.count("DOC00000000001") == 1  # read once per version
    items["DOC00000000001"]["version"] = "2"
    assert _in(admin, kn.refresh, drive=drive)["indexed"] == 1
    tree["ROOTFOLDER0001"].remove("PDF00000000001")
    assert _in(admin, kn.refresh, drive=drive)["removed"] == 1
    status = client.get("/api/sales/knowledge", headers=_h(member)).json()
    assert status["counts"].get("removed") == 1 and status["problems"][0]["status"] == "unsupported"

    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "Collections audit"}).json()

    def search(db):
        from app.models import SalesDeal
        return kn.passages_for(db, db.get(SalesDeal, deal["id"]))
    passages, coverage = _in(member, search)
    assert passages and passages[0]["file"] == "Audit features" and coverage["complete"] is False
    assert "audit" in coverage["terms"]


def test_a_failed_read_keeps_the_last_good_text(team, client, monkeypatch):
    admin = team["admin"]
    items = {"ROOTFOLDER0002": {"id": "ROOTFOLDER0002", "name": "Notes", "mimeType": kn.FOLDER},
             "DOC00000000002": {"id": "DOC00000000002", "name": "Pricing", "mimeType": kn.GDOC, "version": "1"}}
    drive = FakeDrive({"ROOTFOLDER0002": ["DOC00000000002"]}, items)
    monkeypatch.setattr(kn, "configured", lambda: True)
    monkeypatch.setattr(kn, "_drive", lambda: drive)
    client.post("/api/sales/knowledge/roots", headers=_h(admin), json={"link": "ROOTFOLDER0002", "category": "other"})
    _in(admin, kn.refresh, drive=drive)
    items["DOC00000000002"]["version"] = "2"
    monkeypatch.setattr(drive, "export", lambda fileId, mimeType: _Call(lambda: (_ for _ in ()).throw(TimeoutError("drive timed out"))))
    result = _in(admin, kn.refresh, drive=drive)
    assert result["failed"] == 1 and result["removed"] == 0
    row = _in(admin, lambda db: db.query(SalesKnowledgeFile).filter(SalesKnowledgeFile.drive_id == "DOC00000000002").one())
    assert row.status == "indexed" and "1 of 3" in row.error
    assert _in(admin, lambda db: db.query(SalesKnowledgeChunk).filter(SalesKnowledgeChunk.file_id == row.id).count()) == 1


def test_sheets_are_read_tab_by_tab_in_windows_with_notes_and_links():
    calls = []

    class Sheets:
        def spreadsheets(self):
            return self

        def get(self, spreadsheetId, fields, ranges=None, includeGridData=False):
            if not ranges:
                return _Call(lambda: {"sheets": [{"properties": {"title": "Features", "gridProperties": {"rowCount": 250, "columnCount": 3}}},
                                                 {"properties": {"title": "Notes", "gridProperties": {"rowCount": 2, "columnCount": 1}}}]})
            assert includeGridData and "note" in fields and "hyperlink" in fields
            calls.append(ranges[0])
            rows = [{"values": [{"formattedValue": "Feature"}, {"formattedValue": "Plan"}]},
                    {"values": [{"formattedValue": "Audit", "note": "Ask legal first"},
                                {"formattedValue": "Pro", "hyperlink": "https://docs.google.com/document/d/LINKEDDOC00001/edit"}]},
                    {}]
            return _Call(lambda: {"sheets": [{"data": [{"rowData": rows}]}]})

    passages = kn._sheet("SHEET", Sheets())
    assert calls == ["'Features'!A1:Z200", "'Features'!A201:Z400", "'Notes'!A1:Z200"]
    assert passages[0][0].startswith("Features rows 1-")
    assert "Audit (note: Ask legal first) | Pro https://docs.google.com/document/d/LINKEDDOC00001/edit" in passages[0][1]
    assert kn.drive_links(passages[0][1]) == ["LINKEDDOC00001"]


def test_docs_read_tables_and_nested_content_and_slides_read_tables_and_groups():
    def para(text_value, link=None):
        run = {"textRun": {"content": text_value, "textStyle": {"link": {"url": link}} if link else {}}}
        return {"paragraph": {"elements": [run]}}

    document = {"tabs": [{"tabProperties": {"title": "Main"}, "documentTab": {"body": {"content": [
        para("Intro\n"),
        {"table": {"tableRows": [{"tableCells": [{"content": [para("Plan\n")]}, {"content": [para("Price\n")]}]},
                                 {"tableCells": [{"content": [para("Pro\n")]},
                                                 {"content": [{"table": {"tableRows": [{"tableCells": [{"content": [para("Nested 10\n")]}]}]}}]}]}]}},
        para("Deck", "https://docs.google.com/presentation/d/LINKEDDECK0001/edit"),
    ]}}, "childTabs": [{"tabProperties": {"title": "Child"}, "documentTab": {"body": {"content": [para("Child text\n")]}}}]}]}

    class Docs:
        def documents(self):
            return self

        def get(self, **kwargs):
            return _Call(lambda: document)

    passages = kn._doc_tabs("DOC", Docs())
    main = dict(passages)["tab Main"]
    assert "Plan | Price" in main and "Pro | Nested 10" in main and "(https://docs.google.com/presentation/d/LINKEDDECK0001/edit)" in main
    assert dict(passages)["tab Main / Child"] == "Child text"

    def shape(text_value):
        return {"shape": {"text": {"textElements": [{"textRun": {"content": text_value}}]}}}

    deck = {"slides": [{"pageElements": [
        shape("Title\n"),
        {"table": {"tableRows": [{"tableCells": [{"text": {"textElements": [{"textRun": {"content": "Seats"}}]}},
                                                 {"text": {"textElements": [{"textRun": {"content": "50"}}]}}]}]}},
        {"elementGroup": {"children": [shape("Grouped words"), {"elementGroup": {"children": [shape("Deeper")]}}]}},
    ], "slideProperties": {"notesPage": {"pageElements": [shape("Say this")]}}}]}

    class Slides:
        def presentations(self):
            return self

        def get(self, **kwargs):
            return _Call(lambda: deck)

    slide = kn._slides_with_notes("DECK", Slides())[0][1]
    assert "Seats | 50" in slide and "Grouped words" in slide and "Deeper" in slide and "Speaker notes: Say this" in slide


def test_drive_links_keep_only_canonical_drive_ids():
    text_value = ("see https://docs.google.com/spreadsheets/d/SHEETID000001/edit#gid=0, https://drive.google.com/drive/folders/FOLDERID00001) "
                  "https://drive.google.com/open?id=OPENID0000001 https://evil.example/d/NOTDRIVE00001 https://docs.google.com/d/short")
    assert kn.drive_links(text_value) == ["SHEETID000001", "FOLDERID00001", "OPENID0000001"]


def test_the_crawl_follows_drive_links_once_and_reports_unopenable_ones(team, client, monkeypatch):
    admin = team["admin"]
    items = {
        "ROOTFOLDER0003": {"id": "ROOTFOLDER0003", "name": "Repo", "mimeType": kn.FOLDER},
        "DOCLINKS00001": {"id": "DOCLINKS00001", "name": "Index", "mimeType": kn.GDOC, "version": "1"},
        "DOCOUTSIDE001": {"id": "DOCOUTSIDE001", "name": "Battlecard", "mimeType": kn.GDOC, "version": "1"},
    }
    texts = {"DOCLINKS00001": "See https://docs.google.com/document/d/DOCOUTSIDE001/edit and "
                              "https://docs.google.com/document/d/DOCNOACCESS01/edit and itself "
                              "https://docs.google.com/document/d/DOCLINKS00001/edit",
             "DOCOUTSIDE001": "Battlecard text links back https://docs.google.com/document/d/DOCLINKS00001/edit"}
    drive = FakeDrive({"ROOTFOLDER0003": ["DOCLINKS00001"]}, items)
    drive.export = lambda fileId, mimeType: _Call(lambda: texts[fileId].encode())
    monkeypatch.setattr(kn, "configured", lambda: True)
    monkeypatch.setattr(kn, "_drive", lambda: drive)
    client.post("/api/sales/knowledge/roots", headers=_h(admin), json={"link": "ROOTFOLDER0003", "category": "other"})
    first = _in(admin, kn.refresh, drive=drive)
    assert first["indexed"] == 2 and first["files"] == 2, first
    assert any("linked file cannot be opened" in p for p in first["problems"])
    # An unchanged file still leads to what it links, so the linked file is seen again and never removed.
    second = _in(admin, kn.refresh, drive=drive)
    assert second["unchanged"] == 2 and second["removed"] == 0
    row = _in(admin, lambda db: db.query(SalesKnowledgeFile).filter(SalesKnowledgeFile.drive_id == "DOCOUTSIDE001").one())
    assert row.status == "indexed" and "linked" in row.folder_path


def test_search_terms_use_beliefs_and_keep_room_for_synonyms(team, client, monkeypatch):
    from app.models import SalesAssessment, SalesBelief, SalesDeal
    from app.services import profile

    member = team["member"]
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "Collections audit"}).json()
    filler = " ".join(f"word{chr(97 + i)}{chr(97 + j)}" for i in range(6) for j in range(6))  # 36 distinct words

    def seed(db):
        assessment = SalesAssessment(deal_id=deal["id"], version=1, status="draft", thesis=filler)
        db.add(assessment)
        db.flush()
        db.add(SalesBelief(assessment_id=assessment.id, dimension="value", missing="proof of dashboards dashboards dashboards",
                           evidence=[{"source_id": 1, "quote": "we need dashboards"}]))
        db.commit()
    _in(member, seed)
    monkeypatch.setattr(profile, "load_profile", lambda *a, **k: {"sales_knowledge_synonyms": {"Dashboards": ["reports", "analytics"]}})
    terms = _in(member, lambda db: kn.terms_for(db, db.get(SalesDeal, deal["id"])))
    assert terms[0] == "dashboards" and "reports" in terms and "analytics" in terms and len(terms) == kn.MAX_TERMS


def test_a_file_name_match_alone_makes_a_candidate(team, client):
    from app.models import SalesKnowledgeRoot

    admin = team["admin"]

    def seed(db):
        root = SalesKnowledgeRoot(drive_id="ROOTNAME000001", name="Repo", category="other", status="ok")
        db.add(root)
        db.flush()
        f = SalesKnowledgeFile(root_id=root.id, drive_id="DOCNAME0000001", name="Dashboards guide", status="indexed", version="1",
                               indexed_version="1", category="other", chunks=1, seen_crawl="x")
        db.add(f)
        db.flush()
        db.add(SalesKnowledgeChunk(file_id=f.id, ordinal=0, locator="document", body="Nothing that matches here."))
        db.commit()
    _in(admin, seed)
    rows = _in(admin, lambda db: kn._candidates(db, ["dashboards"]))
    assert [r[4] for r in rows] == ["Dashboards guide"]


def test_plans_use_product_knowledge_attach_library_files_and_file_collateral(team, client, monkeypatch):
    from datetime import datetime, timedelta

    from app.models import SalesKnowledgeRoot
    from app.services import sales_planning, sales_prepare
    from tests.test_sales_outreach import Planner

    member, admin = team["member"], team["admin"]
    monkeypatch.setattr(sales_collateral, "render_pdf", lambda title, body, **k: _pdf(title))
    shared = next(f for f in client.get("/api/sales/library", headers=_h(member)).json()["folders"] if f["kind"] == "shared")
    deck = client.post(f"/api/sales/library/folders/{shared['id']}/files", headers=_h(member), files={"file": ("Deck.pdf", _pdf("Deck"))}).json()
    client.patch(f"/api/sales/library/files/{deck['id']}", headers=_h(admin), json={"status": "approved", "sharing": "external",
                                                                                   "review_date": "2099-01-01", "version": 1})
    draft = client.post(f"/api/sales/library/folders/{shared['id']}/files", headers=_h(member), files={"file": ("Draft.pdf", _pdf("Draft"))}).json()

    def knowledge(db):
        root = SalesKnowledgeRoot(drive_id="ROOTK000000001", name="Repo", category="product_features", status="ok")
        db.add(root)
        db.flush()
        f = SalesKnowledgeFile(root_id=root.id, drive_id="DOCK0000000001", name="Pilot guide", status="indexed", version="1",
                               indexed_version="1", category="product_features", chunks=1, seen_crawl="x")
        db.add(f)
        db.flush()
        db.add(SalesKnowledgeChunk(file_id=f.id, ordinal=0, locator="document", body="A pilot runs for four weeks with weekly audit reviews."))
        db.commit()
    _in(admin, knowledge)

    class Rich(Planner):
        def __call__(self, surface, system, payload, **kwargs):
            answer = super().__call__(surface, system, payload, **kwargs)
            if surface == sales_planning.SURFACE:
                assert payload["product_knowledge"]
                first = answer["actions"][0]
                assert {f["id"]: f["ready_to_share"] for f in payload["library_files"]} == {deck["id"]: True, draft["id"]: False}
                first.update(product_refs=[payload["product_knowledge"][0]["id"]], attachments=[deck["id"], draft["id"], 999999])
                answer["collateral"] = [{"title": "Pilot plan for Acme", "audience": "Priya", "purpose": "Scope",
                                         "body": "# Scope\n- Four weeks\n- Weekly audit reviews with the QA team", "for_steps": [first["title"]]}]
            return answer
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "Pilot audit", "contact_name": "Priya Shah",
                                                                    "contact_email": "priya@acmebank.example"}).json()
    client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(member),
                json={"kind": "call", "occurred_at": (datetime.utcnow() - timedelta(hours=1)).isoformat(), "text": "Priya wants a four-week pilot with weekly audit reviews."})
    result = _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=Rich(member.email), sleep=lambda s: None)
    assert result["steps"]["plan"]["collateral"] == 1 and result["steps"]["plan"]["knowledge_passages"] >= 1
    plan = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    first = next(s for s in plan["steps"] if s["title"] == "Touch 0")
    assert deck["id"] in first["attachments"] and draft["id"] not in first["attachments"] and len(first["attachments"]) == 2  # draft and unknown refused, collateral added
    assert any(e.get("file") == "Pilot guide" for e in first["evidence"])
    assert any(r.startswith("Attachment:") and "not approved" in r for r in first["readiness"])
    files = client.get(f"/api/sales/deals/{deal['id']}/library", headers=_h(member)).json()["files"]
    assert any(f["title"] == "Pilot plan for Acme" and f["status"] == "draft" for f in files)
    # Only library files may be attached by hand.
    bad = client.patch(f"/api/sales/tasks/{first['id']}", headers=_h(member), json={"attachments": [123456], "version": first["version"]})
    assert bad.status_code == 422


def test_a_member_edit_takes_the_approval_back_and_the_shared_folder_is_made_once(team, client):
    import pytest as _pytest
    from sqlalchemy.exc import IntegrityError

    from app.models import SalesFolder
    from app.services import sales_library

    member, admin = team["member"], team["admin"]
    shared = next(f for f in client.get("/api/sales/library", headers=_h(member)).json()["folders"] if f["kind"] == "shared")
    up = client.post(f"/api/sales/library/folders/{shared['id']}/files", headers=_h(member),
                     files={"file": ("Pricing.pdf", _pdf("Pricing sheet"))}, data={"title": "Pricing"}).json()
    ok = client.patch(f"/api/sales/library/files/{up['id']}", headers=_h(admin), json={"status": "approved", "version": 1}).json()
    assert ok["status"] == "approved"
    # Someone else's file replaced meanwhile: the stale editor is refused.
    assert client.patch(f"/api/sales/library/files/{up['id']}", headers=_h(member), json={"title": "x", "version": 9}).status_code == 409
    edited = client.patch(f"/api/sales/library/files/{up['id']}", headers=_h(member), json={"description": "Now with discounts", "version": 1}).json()
    assert edited["status"] == "draft"  # what an admin approved is not what is there now

    # One shared folder per workspace, even when two requests race to make it.
    assert _in(member, lambda db: sales_library.shared_folder(db).id) == shared["id"]

    def duplicate(db):
        db.add(SalesFolder(name="Shared sales content", kind="shared", parent_id=None))
        db.flush()
    with _pytest.raises(IntegrityError):
        _in(member, duplicate)

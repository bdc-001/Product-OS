from types import SimpleNamespace
import json
from datetime import datetime

import pytest

from app.failures import PLATFORM_MESSAGE
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.models import CodebaseModule, CodebaseSnapshot, MarketingCampaign, MarketingFeature, MarketingScan, MarketingScanFailure
from app.services import marketing, marketing_manager as manager

@pytest.fixture(autouse=True)
def no_live_manager(monkeypatch, tmp_path):
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    monkeypatch.setattr(manager, "ROOT", tmp_path)
    monkeypatch.setattr(manager, "chat_json", lambda *a, **k: pytest.fail("Tests must mock PMM calls"))
    monkeypatch.setattr("app.config.settings.marketing_sheet_id", "")
from app.services.marketing_video import document_html

@pytest.fixture
def db(tmp_path):
    # Production uses file-backed SQLite; concurrent sessions must own connections.
    engine = create_engine(f"sqlite:///{tmp_path / 'marketing.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()

@pytest.fixture
def client(db):
    from app.api.routers.marketing import router
    app = FastAPI(); app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)

def seed(db, **kwargs):
    row = MarketingFeature(name="AI campaigns", identity="ai campaigns", description="Create campaigns", audience="Sales teams", **kwargs)
    db.add(row); db.commit()
    return row

def test_sheet_updates_are_validated_and_versioned(client, db):
    assert client.post("/marketing/features", json={"name": "  "}).status_code == 422
    created = client.post("/marketing/features", json={"name": "Campaign analytics", "description": "Insights"}).json()
    assert created["source"] == "manual"
    assert client.post("/marketing/features", json={"name": " Campaign ANALYTICS "}).status_code == 409
    saved = client.put(f"/marketing/features/{created['id']}", json={"name": "Campaign analytics", "description": "Edited", "revision": 1}).json()
    assert saved["revision"] == 2
    assert client.put(f"/marketing/features/{created['id']}", json={"name": "Campaign analytics", "revision": 1}).status_code == 409
    assert db.get(MarketingFeature, created["id"]).description == "Edited"

def test_generation_requires_useful_description(client, db):
    row = seed(db, status="draft")
    assert client.post("/marketing/generate", json={"feature_ids": [row.id]}).status_code == 400
    assert client.post("/marketing/generate", json={"feature_ids": []}).status_code == 422
    assert client.post("/marketing/generate", json={"feature_ids": [999]}).status_code == 404

def test_discovery_waits_for_first_manual_entry(db, monkeypatch):
    monkeypatch.setattr(marketing, "chat_json", lambda *a, **k: pytest.fail("No model call before initial sheet"))
    assert marketing.discover_features(db)["count"] == 0

def campaign_content():
    raw = {"strategy": {"positioning": "Manage campaigns in Voice"}, "video": {"title": "Voice campaigns", "scenes": []}}
    for channel in marketing.CHANNELS:
        raw[channel] = {"title": channel.title(), "body": "Complete feature content with a customer benefit. " * 8}
    for i in range(12):
        raw["video"]["scenes"].append({"kind": "hook" if i == 0 else "cta" if i == 11 else "benefit",
            "headline": "Understand your campaigns", "body": "See how your campaigns are performing.",
            "narration": "See how each campaign performs in one clear view.", "evidence": "User supplied description"})
    return raw

def test_content_validation_rejects_incomplete_outputs_and_overflow():
    raw = campaign_content()
    assert marketing.validate_content(raw) == raw
    raw["linkedin"]["body"] = "Outline"
    with pytest.raises(ValueError, match="incomplete"): marketing.validate_content(raw)
    raw = campaign_content(); raw["video"]["scenes"][0]["headline"] = "very " * 20
    with pytest.raises(ValueError, match="readable"): marketing.validate_content(raw)

def test_printable_documents_escape_model_html():
    rendered = document_html("<script>alert(1)</script>", "# Title\n\n<script>alert(2)</script>")
    assert "<script>" not in rendered and "&lt;script&gt;" in rendered and "<h2>Title</h2>" in rendered

def test_generation_failure_never_creates_placeholder_content(db, tmp_path, monkeypatch):
    row = seed(db, status="ready")
    campaign = MarketingCampaign(feature_id=row.id, feature_revision=1, feature_snapshot=marketing.feature_out(row))
    db.add(campaign); db.commit()
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    def fail(*a, **k): raise RuntimeError("Model unavailable")
    monkeypatch.setattr(manager, "chat_json", fail)
    assert marketing.produce_campaign(db, campaign)["ok"] is False
    # No generated content: no decision, no formats, no files. Only the execution log records the failure.
    assert campaign.status == "failed" and not campaign.assets
    assert not campaign.content.get("decision") and not campaign.content.get("formats")
    # People read a polished message; the raw cause goes to the logs and the team's alert, never the page.
    assert campaign.content["log"][-1]["stage"] == "failed" and "Our team has been told" in campaign.content["log"][-1]["error"]
    assert "Model unavailable" not in campaign.content["log"][-1]["error"]

def test_retry_preserves_content_and_skips_successful_video(db, tmp_path, monkeypatch):
    row = seed(db, status="ready")
    campaign = MarketingCampaign(feature_id=row.id, feature_revision=1, feature_snapshot=marketing.feature_out(row),
        content=campaign_content(), assets=[{"filename": "landscape.mp4"}, {"filename": "portrait.mp4"}], status="partial")
    db.add(campaign); db.commit()
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    monkeypatch.setattr(marketing, "chat_json", lambda *a, **k: pytest.fail("Must not regenerate saved content"))
    monkeypatch.setattr("app.services.film_studio.produce", lambda *a, **k: pytest.fail("Must not rerender completed videos"))
    uploaded = []
    monkeypatch.setattr(marketing, "upload_campaign", lambda db, row: uploaded.append(row.id))
    assert marketing.produce_campaign(db, campaign)["ok"] is True
    assert uploaded == [campaign.id] and campaign.status == "completed"

def test_upload_checkpoint_reuses_remote_files(db, tmp_path, monkeypatch):
    row = seed(db)
    campaign = MarketingCampaign(feature_id=row.id, feature_revision=1, feature_snapshot=marketing.feature_out(row), drive_folder_id="folder",
        assets=[{"filename": "one.pdf", "mime": "application/pdf", "file_id": "existing", "drive_root": "root"},
                {"filename": "two.pdf", "mime": "application/pdf"},
                {"filename": "notes.md", "mime": "text/markdown"}])
    db.add(campaign); db.commit()
    folder = tmp_path / str(campaign.id); folder.mkdir()
    (folder / "one.pdf").write_bytes(b"%PDF")
    (folder / "two.pdf").write_bytes(b"%PDF")
    updated = []
    class Files:
        def list(self, **kwargs):
            return SimpleNamespace(execute=lambda **k: {"files": [{"id": "recovered", "webViewLink": "https://drive.google.com/file/recovered"}]})
        def create(self, **kwargs): pytest.fail("Recovered uploads must not be duplicated")
        def update(self, **kwargs):
            updated.append(kwargs["fileId"])
            return SimpleNamespace(execute=lambda **k: {"id": kwargs["fileId"], "webViewLink": "https://drive.google.com/file/existing"})
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    monkeypatch.setattr(marketing, "drive_destination", lambda: {"configured": True, "folder_id": "root"})
    monkeypatch.setattr(marketing, "ensure_year_folder", lambda service, parent, name: f"{parent}-{name}")
    monkeypatch.setattr(marketing, "_service", lambda: SimpleNamespace(files=lambda: Files()))
    monkeypatch.setattr("app.services.marketing_manual.apply_doc_theme", lambda doc_id: None)
    marketing.upload_campaign(db, campaign)
    assert updated == []  # Delivered assets are immutable on a retry.
    assert [a.get("file_id") for a in campaign.assets] == ["existing", "recovered", None]

def test_without_a_drive_folder_files_stay_in_loop_and_a_broken_drive_still_fails(db, monkeypatch, tmp_path):
    # Self-serve (AC-4640): Drive is optional. No folder: nothing to upload and no error. A folder whose Google
    # connection is broken still reports, so an admin fixes it.
    campaign = MarketingCampaign(feature_id=None, status="uploading", assets=[{"filename": "linkedin_post.txt", "channel": "linkedin_post"}])
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    monkeypatch.setattr(marketing, "_service", lambda: pytest.fail("No Drive call without a Drive folder"))
    monkeypatch.setattr(marketing, "drive_destination", lambda: {"configured": False, "folder_id": "", "url": ""})
    marketing._upload_campaign(db, campaign)
    assert not campaign.assets[0].get("file_id")
    monkeypatch.setattr(marketing, "drive_destination", lambda: {"configured": False, "folder_id": "root", "url": ""})
    with pytest.raises(RuntimeError, match="Drive is not configured"):
        marketing._upload_campaign(db, campaign)


def test_drive_gets_one_file_per_content_type_named_after_the_feature():
    assets = [{"filename": "youtube_landscape_video.json", "channel": "youtube_landscape_video"},
              {"filename": "youtube_landscape_video-landscape-thumbnail.png", "channel": "youtube_landscape_video"},
              {"filename": "youtube_landscape_video-captions.srt", "channel": "youtube_landscape_video"},
              {"filename": "youtube_landscape_video-landscape.mp4", "channel": "youtube_landscape_video"},
              {"filename": "youtube_short-portrait.mp4", "channel": "youtube_short"},
              {"filename": "feature_brief.html", "channel": "feature_brief"},
              {"filename": "feature_brief.pdf", "channel": "feature_brief"},
              {"filename": "release_notes.json", "channel": "release_notes", "file_id": "doc",
               "drive_url": "https://docs.google.com/document/d/doc/edit"},
              {"filename": "pmm-decision.json", "channel": "strategy"}]
    # The template pipeline already published the release-note Doc; nothing is re-uploaded for it.
    assert marketing.drive_deliverables(assets, "Agent Testing") == {
        3: ("Product Videos (AI)", "Agent Testing.mp4"), 4: ("Product Videos (AI)", "Agent Testing (Short).mp4"),
        6: ("1 pager (Sales Brief)", "Agent Testing.pdf")}


def test_download_only_allows_manifest_entries(client, db, tmp_path, monkeypatch):
    from app.api.routers import marketing as routes
    row = seed(db)
    campaign = MarketingCampaign(feature_id=row.id, feature_revision=1, feature_snapshot=marketing.feature_out(row), assets=[{"filename": "document.md", "mime": "text/markdown"}])
    db.add(campaign); db.commit()
    folder = tmp_path / str(campaign.id); folder.mkdir(); (folder / "document.md").write_text("safe")
    (folder / "private.txt").write_text("private")
    monkeypatch.setattr(routes, "CAMPAIGN_DIR", tmp_path)
    assert client.get(f"/marketing/campaigns/{campaign.id}/files/document.md").text == "safe"
    assert client.get(f"/marketing/campaigns/{campaign.id}/files/private.txt").status_code == 404


def test_inline_preview_stays_sandboxed_and_only_for_viewable_files(client, db, tmp_path, monkeypatch):
    from app.api.routers import marketing as routes
    row = seed(db)
    campaign = MarketingCampaign(feature_id=row.id, feature_revision=1, feature_snapshot=marketing.feature_out(row),
                                 assets=[{"filename": "feature_brief.html", "mime": "text/html"}, {"filename": "post.md", "mime": "text/markdown"}])
    db.add(campaign); db.commit()
    folder = tmp_path / str(campaign.id); folder.mkdir()
    (folder / "feature_brief.html").write_text("<p>One-pager</p>"); (folder / "post.md").write_text("post")
    monkeypatch.setattr(routes, "CAMPAIGN_DIR", tmp_path)
    shown = client.get(f"/marketing/campaigns/{campaign.id}/files/feature_brief.html?inline=1")
    assert shown.headers["content-disposition"].startswith("inline")
    csp = shown.headers["content-security-policy"]
    assert csp.startswith("sandbox;") and "default-src 'none'" in csp and "allow-scripts" not in csp and "allow-same-origin" not in csp
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/marketing/campaigns/{campaign.id}/files/feature_brief.html").headers["content-disposition"].startswith("attachment")
    assert client.get(f"/marketing/campaigns/{campaign.id}/files/post.md?inline=1").headers["content-disposition"].startswith("attachment")

def test_csv_export_neutralizes_formulas(client, db):
    row = seed(db); row.script = '=HYPERLINK("x")'; db.commit()
    response = client.get("/marketing/features.csv")
    assert response.status_code == 200 and "'=HYPERLINK" in response.text
    assert "Module,Feature,Description,Use Case,Industry" in response.text


QUOTE = "View a breakdown of campaign results by channel."
SELLING = {"problem": "Campaign owners cannot tell which channel actually reached customers.",
           "cost": "Budget keeps going to channels that do not land, and nobody notices for weeks.",
           "cause": "Results arrive as one blended number across channels.",
           "mechanism": ["Open the campaign report", "See results broken down by channel"],
           "why_it_matters": "Owners move effort to the channel that works while the campaign is still running.",
           "why_buy": ["Spend effort where it lands", "Spot a failing channel early"],
           "story": "An ops manager sees replies drop but cannot say whether calls or messages stopped landing until the channel breakdown shows it.",
           "avoid": ["Any uplift percentage"]}

def decision(verdict="approve", selected=("linkedin_post",)):
    selected = selected if verdict == "approve" else ()
    return {"verdict": verdict, "rationale": "A clear customer-facing capability with a specific buyer use case.",
        "audience": "Sales operations", "buyer_problem": "Teams need to understand their campaign results.",
        "positioning": "Understand campaign outcomes by channel.", "evidence_quotes": [QUOTE],
        "missing_evidence": ["Deployment availability is not documented."] if verdict == "defer" else [],
        "cta": "Explore how Voice supports campaign reporting.",
        **({"selling": SELLING} if verdict == "approve" else {}),
        "assignments": [{"format": key, "reason": "This format clearly explains the reporting workflow.", "angle": "Compare campaign outcomes by channel.",
                         "objective": "Help buyers understand the reporting capability.", "outline": ["Customer problem", "Supported workflow"]} for key in selected],
        "omitted_formats": {key: "Additional depth or visual treatment is not justified here." for key in manager.FORMATS if key not in selected}}


def checkpoints(db):
    """Scanned windows and releases, not the per-track "baseline taken" rows."""
    return db.query(MarketingScan).filter(~MarketingScan.branch.like("%:baseline")).count()


def mock_release(monkeypatch, raw):
    release = {"sha": "a" * 40, "base_sha": "b" * 40, "branch": "release/2026-09-10", "merged_at": "2026-09-10T10:00:00Z"}
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: [release])
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"path": "billing-service/internal/service/campaign.go", "text": QUOTE, "added_lines": [QUOTE]}]])
    monkeypatch.setattr(manager, "chat_json", lambda *a, **k: raw)
    return release


def discovered_item(verdict="approve"):
    return {"name": "Channel results", "description": QUOTE, "evidence_quote": QUOTE,
            "evidence_path": "billing-service/internal/service/campaign.go", "decision": decision(verdict)}


@pytest.mark.usefixtures("acme_workspace")
def test_release_discovery_adds_sheet_row_without_auto_queue(db, monkeypatch):
    original = seed(db, status="dismissed", notes="Preserve my notes")
    mock_release(monkeypatch, {"features": [discovered_item()]})
    assert marketing.discover_features(db)["count"] == 1
    assert marketing.discover_features(db)["count"] == 0
    assert db.query(MarketingCampaign).count() == 0
    feature = db.query(MarketingFeature).filter_by(name="Channel results").one()
    assert feature.status == "candidate" and feature.decision["verdict"] == "approve"
    assert feature.tag == "New" and feature.sheet_status == "Not started"
    assert feature.module == "Voice" and feature.summary
    assert feature.evidence[0]["sha"] == "a" * 40
    assert feature.released_at == datetime(2026, 9, 10, 10, 0)   # the release's merge time, naive UTC
    assert marketing.feature_out(feature)["released_at"] == "2026-09-10T10:00:00" and marketing.feature_out(feature)["created_at"]
    assert original.notes == "Preserve my notes" and original.status == "dismissed"

def test_a_feature_without_proof_is_dropped_and_audited_never_added(db, monkeypatch):
    seed(db)
    item = discovered_item(); item["evidence_quote"] = "Invented evidence which is not in the diff."
    mock_release(monkeypatch, {"features": [item]})
    result = marketing.discover_features(db)
    assert result["ok"] and result["count"] == 0 and result["rejected"] == 1   # 3 tries, then dropped
    assert db.query(MarketingFeature).count() == 1 and db.query(MarketingCampaign).count() == 0
    audit = json.loads(next((marketing.CAMPAIGN_DIR / "discovery").glob("*.json")).read_text())
    assert audit["rejected_no_evidence"][0]["name"] == "Channel results"
    assert "verifiable" in audit["rejected_no_evidence"][0]["reason"]


def test_discovery_rejects_unchanged_context_as_new_feature(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {"features": [discovered_item()]})
    monkeypatch.setattr(manager, "release_batches", lambda r: [[{"path": "billing-service/internal/service/campaign.go", "text": QUOTE, "added_lines": ["internal refactor only"]}]])
    result = marketing.discover_features(db)
    assert result["count"] == 0 and result["rejected"] == 1        # an unchanged line never proves a feature
    assert db.query(MarketingFeature).count() == 1 and db.query(MarketingCampaign).count() == 0


def test_a_new_workspace_without_features_still_discovers(db, monkeypatch):
    # Self-serve (AC-4640): no Sheet and no imported list; the first released change is read and its feature added.
    mock_release(monkeypatch, {"features": [discovered_item()]})
    assert db.query(MarketingFeature).count() == 0
    result = manager.discover_released_features(db)
    assert result["ok"] and result["count"] == 1
    assert db.query(MarketingFeature).filter_by(identity="channel results").count() == 1


def test_one_feature_without_proof_does_not_cost_the_good_ones(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    good = discovered_item()
    bad = {**good, "name": "Invented capability", "evidence_quote": "This quote is not in the released diff at all."}
    calls = []
    def answer(surface, prompt, payload, **kwargs):
        calls.append(payload)
        return {"features": [good, bad]} if len(calls) == 1 else {"features": [bad]}
    monkeypatch.setattr(manager, "chat_json", answer)
    result = manager.discover_released_features(db)
    assert result["ok"] and result["count"] == 1 and result["rejected"] == 1
    assert db.query(MarketingFeature).filter_by(identity="channel results").count() == 1
    assert len(calls) == 3                                        # only the bad feature went back for repair
    assert [f["name"] for f in calls[1]["previous"]["features"]] == ["Invented capability"]
    assert "Invented capability" in calls[1]["repair"]


def test_no_release_history_never_falls_back_to_unreleased_index(db, monkeypatch):
    seed(db)
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: None)
    assert not marketing.discover_features(db)["ok"]
    assert db.query(MarketingScan).count() == 0


def test_marketed_name_replaces_internal_names_and_evidence_still_matches(monkeypatch):
    # The wrong names are the workspace's own (Product profile → Correct product names), never in code (AC-4640).
    from app.services import marketing_content
    from app.services.marketing_content import apply_market_name

    monkeypatch.setattr("app.services.content_rules._profile",
                        lambda: {"product_names": "Ledger Watch = Ledger Scan/Monitor, Ledger Scan, Ledger Monitor"})
    assert marketing.marketed_name("Ledger Scan for teams") == "Ledger Watch" and marketing.marketed_name("Payroll") == ""
    renamed = apply_market_name({
        "title": "Ledger Scan for operators",
        "body": "Open Ledger Scan/Monitor feature, then use Ledger Monitor.",
        "customer_evidence": "Ledger Scan source quote stays",
    }, "Ledger Watch")
    assert renamed["title"] == "Ledger Watch for operators"
    assert renamed["body"] == "Open Ledger Watch, then use Ledger Watch."
    assert renamed["customer_evidence"] == "Ledger Scan source quote stays"
    assert marketing_content.market_aliases("Payroll") == []


def test_bind_keeps_source_quotes_and_drops_unsourced():
    source = (
        "A run evaluates recent interactions, groups root causes, and can suggest a prompt patch. "
        "The paid plan lets an operator start a run from the agent."
    )
    sourced = "A run evaluates recent interactions, groups root causes, and can suggest a prompt patch."
    benefit = "Operators can see why an agent is missing outcomes and update the prompt from the analysis instead of reading every call."
    paid = "The paid plan lets an operator start a run from the agent."
    assert manager.bind_evidence_quotes([sourced, benefit, paid], [source]) == [sourced, paid]
    with pytest.raises(ValueError):
        manager.bind_evidence_quotes([benefit], [source])


def test_pmm_decision_is_dynamic_and_evidence_bound():
    assert manager.validate_decision(decision(selected=("linkedin_carousel", "article")), QUOTE)["verdict"] == "approve"
    assert manager.validate_decision(decision("skip"), QUOTE)["assignments"] == []
    assert manager.validate_decision(decision("defer"), QUOTE)["missing_evidence"]
    bad = decision(); bad["assignments"].append(bad["assignments"][0])
    with pytest.raises(ValueError): manager.validate_decision(bad, QUOTE)
    bad = decision(); bad["evidence_quotes"] = ["Unsupported new capability in a made-up source"]
    with pytest.raises(ValueError): manager.validate_decision(bad, QUOTE)
    bad = decision(); bad["omitted_formats"] = {}
    with pytest.raises(ValueError): manager.validate_decision(bad, QUOTE)


def queued_campaign(db, verdict="approve", selected=("linkedin_post",)):
    feature = seed(db, status="candidate")
    feature.description = QUOTE
    db.commit()
    campaign = manager.queue_feature(db, feature, manager.validate_decision(decision(verdict, selected), QUOTE))
    db.commit()
    return campaign


@pytest.mark.parametrize("verdict,status", [("skip", "skipped"), ("defer", "deferred")])
def test_pmm_can_choose_no_production(db, tmp_path, monkeypatch, verdict, status):
    campaign = queued_campaign(db, verdict)
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    monkeypatch.setattr("app.services.marketing_content.write_format", lambda *a: pytest.fail("Unselected formats must never run"))
    monkeypatch.setattr(marketing, "upload_campaign", lambda *a: pytest.fail("No production to upload"))
    assert marketing.produce_campaign(db, campaign)["ok"]
    assert campaign.status == status
    assert (tmp_path / str(campaign.id) / "pmm-decision.json").is_file()


def test_failed_format_does_not_block_others_and_retry_is_resumable(db, tmp_path, monkeypatch):
    campaign = queued_campaign(db, selected=("linkedin_post", "article"))
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    writes, renders, uploads = [], [], []
    def write(brief, plan, assignment):
        writes.append(assignment["format"])
        return {"title": "Channel outcomes", "body": QUOTE}
    def render(key, content, folder, step):
        renders.append(key)
        if key == "linkedin_post" and renders.count(key) == 1:
            raise RuntimeError("Renderer disconnected")
        return [{"filename": f"{key}.md", "mime": "text/markdown", "channel": key}]
    monkeypatch.setattr("app.services.marketing_content.write_format", write)
    monkeypatch.setattr("app.services.marketing_content.render_format", render)
    monkeypatch.setattr(marketing, "upload_campaign", lambda db, c: uploads.append([a["filename"] for a in c.assets]))
    assert not marketing.produce_campaign(db, campaign)["ok"]
    assert "article.md" in uploads[0] and campaign.status == "partial"
    assert marketing.produce_campaign(db, campaign)["ok"]
    assert sorted(writes) == ["article", "linkedin_post"]
    assert sorted(renders) == ["article", "linkedin_post", "linkedin_post"]
    assert campaign.status == "completed"


def test_campaign_key_deduplicates_repeated_refresh_and_allows_edited_version(db):
    campaign = queued_campaign(db)
    feature = db.get(MarketingFeature, campaign.feature_id)
    assert manager.queue_feature(db, feature).id == campaign.id
    feature.revision += 1; db.commit()
    newer = manager.queue_feature(db, feature); db.commit()
    assert newer.id != campaign.id


def test_formats_overlap_and_checkpoint_on_coordinator_thread(db, monkeypatch):
    import threading
    barrier = threading.Barrier(2, timeout=3)
    coordinator = threading.get_ident()
    campaign = queued_campaign(db, selected=("linkedin_post", "article"))
    uploads = []
    def write(brief, plan, assignment):
        assert threading.get_ident() != coordinator
        barrier.wait()  # Serial execution fails this test.
        return {"title": "Specific channel outcomes", "body": QUOTE}
    def upload(session, row):
        assert threading.get_ident() == coordinator
        uploads.append({a.get("channel") for a in row.assets})
    monkeypatch.setattr("app.services.marketing_content.write_format", write)
    monkeypatch.setattr("app.services.marketing_content.render_format", lambda key, *args: [
        {"filename": key + ".pdf", "mime": "application/pdf", "channel": key}])
    monkeypatch.setattr(marketing, "upload_campaign", upload)
    assert manager.produce(db, campaign)["ok"]
    assert all(s["status"] == "completed" for s in campaign.content["formats"].values())
    assert len(uploads[0] - {"strategy"}) == 1
    assert {"linkedin_post", "article"} <= uploads[-1]


def test_multiple_selected_formats_share_one_pmm_campaign(client, db, monkeypatch):
    feature = seed(db); feature.description = QUOTE; db.commit()
    monkeypatch.setattr("app.api.routers.marketing.enqueue", lambda *args: None)
    response = client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["article", "feature_brief", "feature_image"]})
    assert response.status_code == 202
    rows = db.query(MarketingCampaign).all()
    assert len(rows) == 1
    assert set(rows[0].content["requested_formats"]) == {"article", "feature_brief", "feature_image"}


def feature_brief(selected=("linkedin_post",)):
    return {"description": "Campaign owners open the campaign report and see results broken down by channel, so they can tell calls from messages.",
            "sellability": ["Ops managers see which channel reaches customers.", "Owners move effort to the working channel mid-campaign."],
            "marketable": ["Results are broken down by channel.", "The breakdown sits in the campaign report."],
            "selling": SELLING, "audience": "Sales operations", "buyer_problem": "Teams cannot tell which channel reached customers.",
            "positioning": "Understand campaign outcomes by channel.", "evidence_quotes": [QUOTE], "cta": "See the channel breakdown.",
            "assignments": [{"format": key, "reason": "This format clearly explains the reporting workflow.", "angle": "Compare campaign outcomes by channel.",
                             "objective": "Help buyers understand the reporting capability.", "outline": ["Customer problem", "Supported workflow"]} for key in selected]}


def test_chosen_types_get_a_pmm_brief_without_a_format_decision(db, monkeypatch):
    feature = seed(db, status="candidate"); feature.description = QUOTE; db.commit()
    campaign = manager.queue_feature(db, feature, requested_formats=["linkedin_post", "article"]); db.commit()
    prompts, writes = [], []
    def ask(task, prompt, payload, **kwargs):
        prompts.append(prompt)
        return feature_brief(("linkedin_post", "article"))
    def write(brief, plan, assignment):
        writes.append((assignment["format"], plan["marketable"]))
        return {"title": "Channel outcomes", "body": QUOTE}
    monkeypatch.setattr(manager, "chat_json", ask)
    monkeypatch.setattr("app.services.marketing_content.write_format", write)
    monkeypatch.setattr("app.services.marketing_content.render_format", lambda key, *a: [{"filename": f"{key}.md", "mime": "text/markdown", "channel": key}])
    monkeypatch.setattr(marketing, "upload_campaign", lambda *a: None)
    assert manager.produce(db, campaign)["ok"]
    from app.services.content_rules import rules_text
    assert prompts == [rules_text() + manager.BRIEF_PROMPT]  # AC-4589: the content rules come first
    decision = campaign.content["decision"]
    assert decision["mode"] == "manual" and decision["verdict"] == "approve" and decision["omitted_formats"] == {}
    assert decision["description"] and decision["sellability"] and decision["marketable"]
    assert sorted(key for key, _ in writes) == ["article", "linkedin_post"] and writes[0][1] == decision["marketable"]
    assert not feature.decision


def test_pmm_brief_covers_exactly_the_chosen_types():
    assert manager.validate_brief(feature_brief(("article",)), QUOTE, ["article"])["assignments"][0]["format"] == "article"
    with pytest.raises(ValueError, match="exactly"):
        manager.validate_brief(feature_brief(("article", "linkedin_post")), QUOTE, ["article"])
    bad = feature_brief(); bad["evidence_quotes"] = ["Unsupported new capability in a made-up source"]
    with pytest.raises(ValueError):
        manager.validate_brief(bad, QUOTE, ["linkedin_post"])


def test_chosen_types_run_even_after_pmm_skipped_the_feature(client, db, monkeypatch):
    from app.api.routers import marketing as routes
    feature = seed(db, status="candidate", decision={"verdict": "skip", "rationale": "Not selected"}); feature.description = QUOTE; db.commit()
    monkeypatch.setattr(routes, "enqueue", lambda *a: {"id": 12, "kind": "marketing", "status": "queued"})
    monkeypatch.setattr(routes, "job_out", lambda row: row)
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id]}).status_code == 400
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["feature_brief"]}).status_code == 202
    assert db.query(MarketingCampaign).one().content["requested_formats"] == ["feature_brief"]


def test_queue_does_not_duplicate_formats_owned_by_an_active_campaign(db):
    feature = seed(db)
    first = manager.queue_feature(db, feature, requested_formats=["article", "feature_brief"])
    db.commit()
    assert manager.queue_feature(db, feature, requested_format="article").id == first.id
    second = manager.queue_feature(db, feature, requested_formats=["feature_brief", "linkedin_post"])
    db.commit()
    assert second.content["requested_formats"] == ["linkedin_post"]


def test_completed_selection_does_not_restart_failed_siblings(client, db):
    campaign = queued_campaign(db, selected=("linkedin_post", "article"))
    campaign.status = "partial"
    campaign.content = {**campaign.content, "formats": {
        "linkedin_post": {"status": "completed"}, "article": {"status": "failed"}}}
    db.commit()
    response = client.post("/marketing/generate", json={
        "feature_ids": [campaign.feature_id], "formats": ["linkedin_post"]})
    assert response.status_code == 409
    db.refresh(campaign)
    assert campaign.status == "partial"


def test_completed_selection_across_campaigns_does_not_restart_other_formats(client, db):
    campaign = queued_campaign(db, selected=("linkedin_post", "article"))
    feature = db.get(MarketingFeature, campaign.feature_id)
    campaign.status = "partial"
    campaign.content = {**campaign.content, "formats": {
        "linkedin_post": {"status": "completed"}, "article": {"status": "failed"}}}
    db.commit()
    other = manager.queue_feature(db, feature, requested_format="feature_brief")
    other.status = "completed"
    other.content = {**other.content, "formats": {"feature_brief": {"status":"completed"}}}
    db.commit()
    response = client.post("/marketing/generate", json={"feature_ids":[feature.id], "formats":["linkedin_post","feature_brief"]})
    assert response.status_code == 409
    db.refresh(campaign)
    assert campaign.status == "partial" and db.query(MarketingCampaign).count() == 2


def test_feature_stays_in_progress_until_sibling_campaign_finishes(db, monkeypatch):
    campaign = queued_campaign(db)
    feature = db.get(MarketingFeature, campaign.feature_id)
    sibling = manager.queue_feature(db, feature, requested_format="article")
    db.commit()
    monkeypatch.setattr("app.services.marketing_content.write_format", lambda *args: {"title": "Approved", "body": QUOTE})
    monkeypatch.setattr("app.services.marketing_content.render_format", lambda *args: [])
    monkeypatch.setattr(marketing, "upload_campaign", lambda *args: None)
    assert manager.produce(db, campaign)["ok"]
    assert sibling.status == "queued"
    assert feature.sheet_status == "In Progress"


def test_two_campaigns_run_together_with_separate_sessions(db, monkeypatch):
    import threading
    barrier = threading.Barrier(2, timeout=3)
    campaign = queued_campaign(db)
    feature = db.get(MarketingFeature, campaign.feature_id)
    feature.revision += 1; db.commit()
    second = manager.queue_feature(db, feature); db.commit()
    def finish(session, row, progress):
        assert session is not db
        barrier.wait()
        row.status = "completed"; session.commit()
        progress("done", {"status": "done"})
        return {"ok": True}
    monkeypatch.setattr(marketing, "produce_campaign", finish)
    result = manager.drain_queue(db)
    assert result["ok"] and len(result["campaigns"]) == 2
    assert campaign.status == second.status == "completed"


def test_render_failure_keeps_approved_copy(db, monkeypatch):
    campaign = queued_campaign(db)
    calls = []
    monkeypatch.setattr("app.services.marketing_content.write_format", lambda *args: calls.append(1) or {"title": "Approved title", "body": QUOTE})
    def fail(*args):
        raise RuntimeError("Chromium crashed")
    monkeypatch.setattr("app.services.marketing_content.render_format", fail)
    monkeypatch.setattr(marketing, "upload_campaign", lambda *args: None)
    assert not manager.produce(db, campaign)["ok"]
    assert not manager.produce(db, campaign)["ok"]
    assert calls == [1]
    assert campaign.content["formats"]["linkedin_post"]["content"]["title"] == "Approved title"


def test_release_notes_use_the_template_pipeline_only(tmp_path, monkeypatch):
    from queue import Queue
    from app.services import marketing_content
    published = []
    def publish(feature, **kwargs):
        published.append(feature)
        return {"note": {"title": "Inbound Agent", "dek": "Take inbound calls.", "sections": []},
                "doc_id": "doc-1", "url": "https://docs.google.com/document/d/doc-1/edit", "images": 3, "screenshots": 2}
    monkeypatch.setattr("app.services.release_note.publish_feature_note", publish)
    monkeypatch.setattr(marketing_content, "write_format", lambda *a, **k: pytest.fail("No campaign writer for release notes"))
    events = Queue()
    brief = {"name": "Inbound Agent", "description": "Answer inbound calls.", "module": "Voice",
             "evidence": [{"quote": "inbound gate", "paths": ["svc/inbound.go"]}]}
    manager._format_lane(brief, decision(), {"format": "release_notes"}, {}, tmp_path, events)
    seen = [events.get() for _ in range(events.qsize())]
    assert published[0]["name"] == "Inbound Agent" and published[0]["evidence_paths"] == ["svc/inbound.go"]
    final = [value for event, key, value in seen if event == "state"][-1]
    assert final["status"] == "completed" and final["content"]["doc_url"].endswith("doc-1/edit")
    assets = [value for event, key, value in seen if event == "assets"][0]
    assert assets[0]["drive_url"] and assets[0]["file_id"] == "doc-1"
    with pytest.raises(ValueError, match="publish_feature_note"):
        marketing_content.render_format("release_notes", {"title": "Old"}, tmp_path)


def test_dismissed_feature_cancels_pending_production(db, tmp_path, monkeypatch):
    campaign = queued_campaign(db)
    db.get(MarketingFeature, campaign.feature_id).status = "dismissed"; db.commit()
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    assert marketing.produce_campaign(db, campaign)["ok"]
    assert campaign.status == "cancelled"


def test_unattended_refresh_does_not_auto_start_production(db, monkeypatch):
    monkeypatch.setattr(manager, "discover_released_features", lambda *a: {"ok": True, "count": 1})
    called = []
    monkeypatch.setattr(manager, "drain_queue", lambda *a: called.append("drain") or {"ok": True})
    monkeypatch.setattr(manager, "schedule_pending", lambda *a: called.append("dispatch") or SimpleNamespace(id=9))
    result = manager.refresh_marketing(db)
    assert result["production"]["ok"] and result["production_job_id"] is None
    result = manager.refresh_marketing(db, lambda *a: None)
    assert result["production_job_id"] is None
    assert called == []


def test_refresh_marketing_syncs_sheet_then_discovers_then_writes_back(db, monkeypatch):
    seed(db)
    order = []
    monkeypatch.setattr(marketing, "seed_mastersheet", lambda db: order.append("seed") or {"ok": True, "added": 0})
    monkeypatch.setattr("app.services.gsheets.pull_into", lambda db: order.append("pull") or {"ok": True, "added": 1, "updated": 0})
    monkeypatch.setattr(manager, "discover_released_features", lambda *a: order.append("discover") or {"ok": True, "count": 1, "error": ""})
    monkeypatch.setattr("app.services.gsheets.push_from", lambda db: order.append("push") or {"ok": True, "count": 2})
    result = manager.refresh_marketing(db)
    assert order == ["seed", "pull", "discover", "push"]
    assert result["ok"] and result["count"] == 1
    assert result["filtered"]["hidden"] == 0
    assert result["sheet_pull"]["added"] == 1 and result["sheet_push"]["count"] == 2
    assert result["production_job_id"] is None


def test_queue_resumes_interrupted_stages_only(db, tmp_path, monkeypatch):
    campaign = queued_campaign(db)
    campaign.status = "rendering"; db.commit()
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    def finish(db, row, step):
        row.status = "completed"; db.commit()
        return {"ok": True}
    monkeypatch.setattr(marketing, "produce_campaign", finish)
    assert manager.drain_queue(db)["ok"]
    assert campaign.status == "completed"
    assert manager.drain_queue(db)["campaigns"] == []


def test_marketing_tasks_use_the_workspaces_marketing_model(ai_ready):
    from app.clients.llm import model_for
    assert model_for("marketing_manager") == model_for("marketing_writer") == model_for("marketing_review") == "claude-test-marketing"


def test_writer_copy_goes_to_the_pm_without_a_model_editor(monkeypatch):
    from app.services import marketing_content as content
    calls = []
    def model(surface, prompt, payload, **kw):
        calls.append(surface)
        return {"title": "See campaign outcomes by channel", "body": QUALITY_POST}
    monkeypatch.setattr(content, "chat_json", model)
    result = content.write_format({"description": QUOTE}, decision(), decision()["assignments"][0])
    assert result["review"] == {"passed": None, "mode": "human"}
    assert calls == ["marketing_writer"]


def test_manual_requires_operator_workflow_and_boundaries():
    from app.services.marketing_content import ReleaseNotes
    with pytest.raises(ValueError, match="manual needs"):
        ReleaseNotes.model_validate({"title": "Team Insights", "dek": "A detailed guide to reviewing an agent.",
            "sections": [{"role": "overview", "heading": "Overview", "body": QUOTE * 2}] * 6,
            "cta": "Review a recent run."})


def test_manual_sheet_rows_are_not_auto_queued_on_refresh(db, monkeypatch):
    feature = seed(db); feature.description = QUOTE; db.commit()
    monkeypatch.setattr(manager, "discover_released_features", lambda *a: {"ok": True, "count": 0})
    monkeypatch.setattr(manager, "schedule_pending", lambda db: SimpleNamespace(id=7))
    manager.refresh_marketing(db, lambda *a: None)
    manager.refresh_marketing(db, lambda *a: None)
    assert db.query(MarketingCampaign).count() == 0


def test_buyer_sellable_keeps_operator_tools_and_drops_engineer_work():
    assert marketing.buyer_sellable(
        "Phone Number rotation",
        summary="Rotate outbound DIDs so campaigns do not burn a single number.",
        description="Campaign operators spread outbound traffic across a pool of numbers.",
        audience="Collections and sales campaign operators",
    )[0]
    assert marketing.buyer_sellable(
        "Agent Testing", summary="Ship with confidence.",
        description="Try your agent on a real call before customers hear it.",
        audience="All 4 verticals",
    )[0]
    assert marketing.buyer_sellable(
        "AI Agent Builder", summary="Idea to live agent, no engineering.",
        description="Build a launch-ready voice agent without writing code.",
        audience="All 4 verticals", benefit="Idea to live agent, no engineering",
    )[0]
    assert not marketing.buyer_sellable(
        "Developer API", description="Engineering teams add leads programmatically.",
        audience="E-commerce, BFSI",
    )[0]
    assert not marketing.buyer_sellable(
        "Gemini Explicit Caching", description="Cache Gemini prompts for cheaper completions.",
        audience="Internal engineering",
    )[0]
    assert marketing.buyer_sellable(
        "Warm Transfer Agent Whisper",
        summary="Coach the human before they join the live call.",
        description="Operators whisper context to the receiving agent during warm transfer.",
        audience="Contact-center and CX operations leaders",
        module="Released",
    )[0]
    assert marketing.buyer_sellable(
        "Campaign Scheduling",
        summary="Hold a campaign until Monday 10:00.",
        description="Ops schedules a collections blast for the next working window.",
        audience="BFSI, Collections",
    )[0]
    assert marketing.buyer_sellable(
        "Phone Number Round-Robin",
        summary="Rotate outbound DIDs so campaigns do not burn a single number.",
        description="Campaign operators spread outbound traffic across a pool of numbers.",
        audience="Collections and sales campaign operators",
    )[0]


def test_buyers_decide_whether_developer_work_is_sellable(monkeypatch):
    """AC-4640: a developer platform sells its APIs and SDKs; other products skip them. The buyers are the workspace's."""
    import app.services.profile as profile

    feature = dict(name="Document translation tools", description="Developers translate PDFs programmatically.",
                   audience="All industries")
    monkeypatch.setattr(profile, "load_profile", lambda: {"pm_personas": "Contact-center managers", "industries": "Retail"})
    assert not marketing.buyer_sellable(**feature)[0]
    monkeypatch.setattr(profile, "load_profile", lambda: {"pm_personas": "Developers building voice apps", "industries": ""})
    assert marketing.buyer_sellable(**feature)[0]
    assert not marketing.buyer_sellable("Release pipeline speed-up", audience="Internal engineering")[0]   # never sold


def test_discovery_prompt_names_the_workspace_buyers_and_rules(monkeypatch):
    from app.services import prompts

    monkeypatch.setattr(prompts, "_profile", lambda: {"company_name": "Acme", "pm_personas": "Developers building voice apps",
                                                       "launch_rules": "Skip pricing changes."})
    text = prompts.render_prompt(manager.MANAGER_PROMPT + manager.DISCOVERY_INSTRUCTION)
    assert "Developers building voice apps" in text and "Skip pricing changes." in text
    for word in ("collections", "admissions", "contact-center", "DID", "warm transfer"):
        assert word.lower() not in text.lower(), word


def test_the_marketing_policy_reaches_the_pmm_prompt(monkeypatch):
    """Layer 2: how strict, always and never lines and other rules are the workspace's own; layer 1 names no product's
    offers, features or font."""
    from app.services import marketing_policy, prompts

    monkeypatch.setattr(prompts, "_profile", lambda: {
        "company_name": "Acme", "marketing_bar": "strict", "marketing_always": "- Integrations\nIntegrations\n\nPublic API",
        "marketing_never": "Pricing pages", "launch_rules": "Free trials are never offered."})
    text = prompts.render_prompt(manager.MANAGER_PROMPT)
    assert "[[" not in text
    assert marketing_policy.BARS["strict"]["rule"] in text
    assert "- Integrations\n- Public API\n" in text and "- Pricing pages" in text and "Free trials are never offered." in text
    assert text.count("- Integrations") == 1
    built_in = manager.MANAGER_PROMPT + manager.DISCOVERY_INSTRUCTION + manager.FORMAT_GUIDE
    for word in ("scheduled analysis", "Nunito", "SSO", "tenancy", "Small tools those buyers"):
        assert word.lower() not in built_in.lower(), word


def test_marketing_policy_defaults_to_balanced_and_cleans_lines():
    from app.services import marketing_policy

    policy = marketing_policy.clean({"marketing_bar": "wild", "marketing_always": "\n".join(f"Item {i}" for i in range(40))})
    assert policy["bar"] == "balanced" and len(policy["always"]) == marketing_policy.MAX_LINES and policy["never"] == []
    block = marketing_policy.prompt_block(marketing_policy.clean({}))
    assert "Balanced" in block and "Always worth" not in block and "Never worth" not in block


def test_the_never_list_drops_features_by_name(monkeypatch):
    """The old fixed SSO / tenancy / roles filter is now the workspace's own never list: short lines filter names,
    long ones only guide the PMM; an always line lets developer work through."""
    import app.services.profile as profile
    from app.services import marketing_policy

    sso = dict(name="SSO & Tenancy Management", description="Employees log in with company SSO.", audience="All industries")
    roles = dict(name="Roles & Permissions", description="Control who can launch campaigns.", audience="All industries")
    monkeypatch.setattr(profile, "load_profile", lambda: {})
    assert marketing.buyer_sellable(**sso)[0] and marketing.buyer_sellable(**roles)[0]   # no policy: the PMM decides
    never = "SSO\nTenancy\nRoles and permissions\nInternal tools, refactors and tests"
    monkeypatch.setattr(profile, "load_profile", lambda: {"marketing_never": never})
    ok, reason = marketing.buyer_sellable(**sso)
    assert not ok and reason.endswith(": SSO")
    assert not marketing.buyer_sellable(**roles)[0]
    assert not marketing.buyer_sellable("Multi-tenancy for agencies")[0]
    assert marketing.buyer_sellable("A/B tests for campaigns", description="Compare two scripts.")[0]   # a long line is no filter
    assert marketing_policy.blocked_by("Lasso tool") == ""

    api = dict(name="Public API for leads", description="Engineering teams add leads programmatically.", audience="All industries")
    monkeypatch.setattr(profile, "load_profile", lambda: {"pm_personas": "Sales teams"})
    assert not marketing.buyer_sellable(**api)[0]
    monkeypatch.setattr(profile, "load_profile", lambda: {"pm_personas": "Sales teams", "marketing_always": "Public API"})
    assert marketing.buyer_sellable(**api)[0]



def test_hide_unsellable_dismisses_without_deleting(db):
    keep = seed(db)
    drop = MarketingFeature(
        name="Developer API", identity="developer api",
        description="Engineering teams add, update, archive, and fetch leads programmatically.",
        audience="E-commerce, BFSI", status="draft", source="mastersheet",
    )
    db.add(drop)
    db.commit()
    result = marketing.hide_unsellable_features(db)
    assert result["hidden"] == 1 and result["names"] == ["Developer API"]
    assert db.get(MarketingFeature, drop.id).status == "dismissed"
    assert db.get(MarketingFeature, drop.id).tag == "Not selected"
    assert db.get(MarketingFeature, keep.id).status == "draft"
    assert db.query(MarketingFeature).count() == 2


def test_discovery_skips_engineer_facing_even_if_pmm_approves(db, monkeypatch):
    seed(db)
    item = discovered_item()
    item["name"] = "Gemini Explicit Caching"
    item["audience"] = "Internal engineering"
    item["decision"] = {**item["decision"], "audience": "Internal engineering"}
    mock_release(monkeypatch, {"features": [item]})
    result = marketing.discover_features(db)
    assert result["ok"] and result["count"] == 0 and result["rejected"] == 1
    assert db.query(MarketingFeature).filter_by(name="Gemini Explicit Caching").first() is None


def test_discovery_keeps_phone_number_rotation(db, monkeypatch):
    seed(db)
    item = discovered_item()
    item["name"] = "Phone Number rotation"
    item["summary"] = "Rotate outbound DIDs across campaigns."
    item["audience"] = "Campaign operators"
    item["decision"] = {**item["decision"], "audience": "Campaign operators"}
    mock_release(monkeypatch, {"features": [item]})
    assert marketing.discover_features(db)["count"] == 1
    row = db.query(MarketingFeature).filter_by(name="Phone Number rotation").one()
    assert row.status == "candidate" and row.decision["verdict"] == "approve"


def test_mastersheet_seed_imports_features(db, tmp_path):
    csv_path = tmp_path / "mastersheet.csv"
    csv_path.write_text(
        "Module,Feature,Priority,Hook,Use Case,Who To Market To,Start Date,End Date,Status,Script,Video\n"
        "AI Agents,Agent Testing,P1,Ship with confidence,Try your agent on a real call before customers.,All verticals,10-09-26,17-09-26,In Progress,,\n"
        "Platform,PII Masking,P1,Privacy built in,Sensitive data is masked across views.,BFSI,,,,,\n"
        "Integrations,Developer API,P3,Build exactly what your ops need,Engineering teams fetch leads programmatically.,E-commerce,,,,,\n",
        encoding="utf-8",
    )
    first = marketing.seed_mastersheet(db, csv_path)
    second = marketing.seed_mastersheet(db, csv_path)
    assert first["added"] == 2 and second["added"] == 0
    assert db.query(MarketingFeature).filter_by(name="Developer API").first() is None
    rows = db.query(MarketingFeature).order_by(MarketingFeature.name).all()
    assert rows[0].tag == "New" and rows[0].module == "AI Agents"
    assert rows[0].sheet_status == "In Progress"
    assert "real call" in rows[0].description
    assert rows[0].summary


def test_api_accepts_draft_for_pmm_judgment_without_human_ready(client, db, monkeypatch):
    from app.api.routers import marketing as routes
    feature = seed(db, status="draft"); feature.description = QUOTE; db.commit()
    monkeypatch.setattr(routes, "enqueue", lambda *a: {"id": 9, "kind": "marketing", "status": "queued"})
    monkeypatch.setattr(routes, "job_out", lambda row: row)
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id]}).status_code == 202
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id]}).status_code == 202
    assert db.query(MarketingCampaign).count() == 1
    assert db.get(MarketingFeature, feature.id).tag == "In pipeline"


def test_generate_queues_a_single_requested_content_type(client, db, monkeypatch):
    from app.api.routers import marketing as routes
    from app.services.marketing_status import content_inventory
    feature = seed(db, status="draft")
    feature.description = QUOTE
    db.commit()
    monkeypatch.setattr(routes, "enqueue", lambda *a: {"id": 11, "kind": "marketing", "status": "queued"})
    monkeypatch.setattr(routes, "job_out", lambda row: row)
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["linkedin_carousel"]}).status_code == 202
    campaign = db.query(MarketingCampaign).one()
    assert campaign.run_key == f"pmm-format-v1:{feature.id}:{feature.revision}:linkedin_carousel"
    assert campaign.content["requested_formats"] == ["linkedin_carousel"]
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["release_notes"]}).status_code == 202
    assert db.query(MarketingCampaign).count() == 2
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["not_a_format"]}).status_code == 422
    inventory = content_inventory(feature, db.query(MarketingCampaign).all())
    assert inventory["linkedin_carousel"]["status"] in {"queued", "planning", "generating", "rendering", "uploading"}
    assert inventory["linkedin_carousel"]["campaign_id"] == campaign.id
    assert inventory["article"]["status"] == "not_started"


def test_release_batches_pin_source_and_exclude_secrets(monkeypatch):
    calls = []
    def git(root, *args, **kwargs):
        calls.append(args)
        if "--name-only" in args:
            return SimpleNamespace(returncode=0, stdout="billing-service/internal/service/campaign.go\nbilling-service/.env\nother-product/README.md\n")
        return SimpleNamespace(returncode=0, stdout="+++ b/billing-service/internal/service/campaign.go\n unchanged context\n+" + QUOTE + "\n-deleted capability\n")
    monkeypatch.setattr("app.services.codebase._git", git)
    batches = list(manager.release_batches({"sha": "a" * 40, "base_sha": "b" * 40}))
    assert len(calls) == 2
    assert "a" * 40 in calls[1] and "b" * 40 in calls[1]
    assert batches[0][0]["added_lines"] == [QUOTE]
    assert "deleted capability" not in batches[0][0]["text"]


def test_refresh_fetches_branches_before_pmm_and_preserves_other_steps(db, monkeypatch, tmp_path):
    from app.services import refresh
    calls = []
    monkeypatch.setattr(refresh, "codebase_root", lambda: tmp_path)
    monkeypatch.setattr(refresh, "latest_snapshot", lambda db: None)
    monkeypatch.setattr(refresh, "update_index", lambda *a, **k: calls.append("index") or {})
    monkeypatch.setattr(refresh, "list_recent_branches", lambda **k: calls.append("fetch") or {"branches": []})
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", lambda *a, **k: calls.append("releases") or [])
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: calls.append("competitors") or {"ok": True, "created": 2})
    monkeypatch.setattr(manager, "refresh_marketing_repository", lambda *a, **k: calls.append("marketing") or {"ok": True})
    result = refresh.refresh_platform(db, lambda *a: None)
    # Without repository rows the local checkout is the one repository pass (repository:0).
    assert result["ok"] and result["steps"]["repository:0"]["steps"]["marketing"]["ok"]
    assert result["repositories"] == [{"repository_id": None, "repository": "Local checkout", "status": "passed", "error": ""}]
    assert result["steps"]["competitors"]["count"] == 2
    # Each repository's pass (index, fetch, release, discovery) runs first; competitors are workspace-wide.
    assert calls == ["index", "fetch", "releases", "marketing", "competitors"]


def test_layout_failure_requests_revised_copy_on_retry(db, tmp_path, monkeypatch):
    campaign = queued_campaign(db)
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    calls = []
    def write(*args, **kwargs):
        calls.append(kwargs)
        return {"title": "Feature report", "body": QUOTE}
    attempts = []
    def render(*args):
        attempts.append(1)
        if len(attempts) == 1: raise ValueError("Headline exceeds its safe area")
        return []
    monkeypatch.setattr("app.services.marketing_content.write_format", write)
    monkeypatch.setattr("app.services.marketing_content.render_format", render)
    monkeypatch.setattr(marketing, "upload_campaign", lambda *a: None)
    assert marketing.produce_campaign(db, campaign)["ok"]
    assert len(attempts) == 2
    assert calls[1]["repair"] == "Headline exceeds its safe area"


def visual_brief(**overrides):
    return {
        "product": "Analytics",
        "feature": "Channel Breakdown",
        "title": "See which channel carries each campaign",
        "dek": "Channel Breakdown splits every campaign result by calling, WhatsApp, SMS and email, so reviews start from the channel that moved instead of one blended total.",
        "audience": "Campaign managers and operations leads who review outbound campaigns",
        "positioning": {"problem": "Campaign reviews start from one blended total, so teams cannot tell which channel moved results.",
                        "buyer": "Heads of campaign operations; used weekly by campaign managers.",
                        "why_pay": "Budget and effort go to the channel that actually works instead of being spread on guesswork."},
        "problem": {"heading": "One total hides the channel that moved",
                    "text": "A campaign total shows how much happened, not which channel did the work or which one needs attention."},
        "solution": {"heading": "Every result, split by channel",
                     "text": "Open a campaign and read calling, WhatsApp, SMS and email side by side for the same period and filters."},
        "visuals": [{"kind": "diagram", "heading": "How a channel review runs", "diagram": {"kind": "flow", "nodes": [
            {"label": "Open the campaign", "text": "Pick the campaign under review."},
            {"label": "Read by channel", "text": "Compare channels in the same window."},
            {"label": "Carry one question", "text": "Bring that difference into the review."}]}}],
        "value": [
            {"icon": "layers", "title": "Spot the channel that dips", "text": "Each channel keeps its own row, so a drop is easy to place."},
            {"icon": "filter", "title": "Filters that carry over", "text": "The breakdown uses the period and conditions you already applied."},
            {"icon": "chart", "title": "Totals that reconcile", "text": "Channel rows add up to the campaign total on the same card."}],
        "cta": "Available in Acme Voice Analytics. Ask your Acme team for a walkthrough.",
        **overrides}


def visual_carousel(**slide_overrides):
    slides = [
        {"layout": "hook", "visual": "statement", "headline": "One campaign total hides the answer",
         "body": "The number tells you how much happened.", "points": [], "evidence": QUOTE},
        {"layout": "problem", "visual": "contrast", "headline": "Totals against channels",
         "body": "Same campaign, two very different readings.", "points": ["One blended total", "Four channel results"], "evidence": QUOTE},
        {"layout": "steps", "visual": "steps", "headline": "How the review runs",
         "body": "Three moves before the meeting.", "points": ["Open the campaign", "Read by channel", "Carry one question"], "evidence": QUOTE},
        {"layout": "proof", "visual": "spotlight", "headline": "Voice breaks results out by channel",
         "body": "The breakdown sits with the campaign.", "points": ["Per channel results"], "evidence": QUOTE},
        {"layout": "benefit", "visual": "spotlight", "headline": "Reviews start on the difference",
         "body": "Discussion opens where results diverge.", "points": ["A focused question"], "evidence": QUOTE},
        {"layout": "cta", "visual": "statement", "headline": "Read your last campaign again",
         "body": "Start with the channel that moved.", "points": [], "evidence": QUOTE},
    ]
    if slide_overrides:
        slides[1] = {**slides[1], **slide_overrides}
    return {"title": "Read a campaign channel by channel", "body": QUALITY_POST, "slides": slides}


def test_brief_is_a_sales_one_pager_not_a_prose_document():
    from app.services.marketing_content import validate_format
    value = validate_format("feature_brief", visual_brief())
    assert "## One total hides the channel that moved" in value["body"] and "## Why teams pay for it" in value["body"]
    assert "guesswork" not in value["body"]
    assert 120 <= len(value["body"].split()) <= 260
    long_card = {"icon": "chart", "title": "Totals that reconcile", "text": "Channel rows add up to the campaign total on the same card. " * 2}
    with pytest.raises(ValueError, match="at most|within 16 words"):
        validate_format("feature_brief", visual_brief(value=[*visual_brief()["value"][:2], long_card]))
    with pytest.raises(ValueError, match="sells the outcome"):
        validate_format("feature_brief", visual_brief(title="Channel Breakdown"))
    with pytest.raises(ValueError, match="positioning"):
        validate_format("feature_brief", visual_brief(positioning=None))


def test_brief_keeps_one_or_two_honest_visuals_and_three_distinct_reasons():
    from app.services.marketing_content import validate_format
    diagram = visual_brief()["visuals"][0]
    with pytest.raises(ValueError, match="at least 1|too_short"):
        validate_format("feature_brief", visual_brief(visuals=[]))
    with pytest.raises(ValueError, match="at most one diagram"):
        validate_format("feature_brief", visual_brief(visuals=[diagram, {**diagram, "heading": "A second diagram"}]))
    with pytest.raises(ValueError, match="verified screenshot id"):
        validate_format("feature_brief", visual_brief(visuals=[{"kind": "screenshot", "heading": "Every channel at once",
                                                                "caption": "Channel Breakdown on a campaign."}]))
    with pytest.raises(ValueError, match="at least three"):
        validate_format("feature_brief", visual_brief(visuals=[{**diagram, "diagram": {**diagram["diagram"], "nodes": diagram["diagram"]["nodes"][:2]}}]))
    reasons = visual_brief()["value"]
    with pytest.raises(ValueError, match="different point"):
        validate_format("feature_brief", visual_brief(value=[*reasons[:2], {**reasons[2], "title": reasons[0]["title"]}]))


def test_brief_diagrams_can_carry_content_and_pair_different_devices():
    from app.services.marketing_content import validate_format
    from app.services.marketing_onepager import onepager_html, onepager_text
    cards = {"kind": "diagram", "heading": "What each channel row shows", "diagram": {"kind": "cards", "nodes": [
        {"label": "Calling", "text": "Connected and missed calls.", "points": ["Connects by hour", "Retries pending"]},
        {"label": "WhatsApp", "points": ["Delivered and read", "Replies"]},
        {"label": "SMS", "text": "Delivery for the same window."}]}}
    chat = {"kind": "diagram", "heading": "A review in practice", "caption": "Illustrative example.", "diagram": {"kind": "exchange", "nodes": [
        {"label": "Manager", "text": "Which channel dropped this week?"},
        {"label": "Breakdown", "text": "WhatsApp replies fell while calling held.", "event": True},
        {"label": "Analyst", "text": "Then we review the template first."}]}}
    value = validate_format("feature_brief", visual_brief(visuals=[cards, chat]))
    assert "Retries pending" in onepager_text(value) and "Connects by hour" in value["body"]
    page = onepager_html(value)
    assert 'class="dia cards"' in page and 'class="turn left"' in page and 'class="turn right"' in page and 'class="turn event"' in page
    unflagged = {**chat, "diagram": {**chat["diagram"], "nodes": [{**n, "event": False} for n in chat["diagram"]["nodes"]]}}
    with pytest.raises(ValueError, match="two speakers"):
        validate_format("feature_brief", visual_brief(visuals=[unflagged]))
    compare = {"kind": "diagram", "heading": "Before and after", "diagram": {"kind": "compare", "nodes": [
        {"label": "Today", "points": ["One blended total"]}, {"label": "With the breakdown", "points": ["Four channel rows", "Same filters"]}]}}
    with pytest.raises(ValueError, match="2-3 points"):
        validate_format("feature_brief", visual_brief(visuals=[compare]))
    with pytest.raises(ValueError, match="Only cards and compare"):
        validate_format("feature_brief", visual_brief(visuals=[{**chat, "diagram": {**chat["diagram"], "nodes": [
            {**n, "points": ["A point here"]} for n in chat["diagram"]["nodes"]]}}]))
    timeline = {"kind": "diagram", "heading": "One campaign day", "diagram": {"kind": "timeline", "nodes": [
        {"label": "9:00", "text": "Calling opens."}, {"label": "13:00", "text": "Pause for lunch."}, {"label": "18:00", "text": "Calls stop."}]}}
    assert 'class="dia tl"' in onepager_html(validate_format("feature_brief", visual_brief(visuals=[timeline])))


def test_one_pager_log_keeps_the_last_three_other_features(monkeypatch, tmp_path):
    import types
    from app.services import marketing_onepager
    monkeypatch.setattr(marketing_onepager, "ONEPAGER_LOG", types.SimpleNamespace(path=lambda: tmp_path / "onepager-log.json"))
    for name, kind in [("A", "flow"), ("B", "cards"), ("C", "timeline"), ("D", "exchange"), ("B", "compare")]:
        marketing_onepager.record_onepager({"feature": name, "title": f"{name} title", "visuals": [{"kind": "diagram", "diagram": {"kind": kind}}]})
    recent = marketing_onepager.recent_onepagers("Channel Breakdown")
    assert [(e["feature"], e["devices"]) for e in recent] == [("C", ["timeline"]), ("D", ["exchange"]), ("B", ["compare"])]
    assert [e["feature"] for e in marketing_onepager.recent_onepagers("d")] == ["A", "C", "B"]


def test_carousel_slides_carry_a_visual_not_a_paragraph():
    from app.services.marketing_content import validate_format
    value = validate_format("linkedin_carousel", visual_carousel())
    assert [slide["visual"] for slide in value["slides"]][:3] == ["statement", "contrast", "steps"]
    with pytest.raises(ValueError, match="supporting line|at most"):
        validate_format("linkedin_carousel", visual_carousel(body="A campaign total tells you how much happened. " * 3))
    with pytest.raises(ValueError, match="short labels"):
        validate_format("linkedin_carousel", visual_carousel(points=["A blended total tells you how much happened overall", "Channels"]))
    with pytest.raises(ValueError, match="supported figure"):
        validate_format("linkedin_carousel", visual_carousel(visual="stat", points=["One blended total", "Channel results"]))


def test_carousel_rejects_one_treatment_repeated():
    from app.services.marketing_content import validate_format
    content = visual_carousel()
    content["slides"] = [{**slide, "visual": "statement", "points": []} if slide["layout"] not in {"steps", "problem"}
                         else {**slide, "visual": "steps"} for slide in content["slides"]]
    with pytest.raises(ValueError, match="three distinct visual treatments"):
        validate_format("linkedin_carousel", content)


QUALITY_POST = """A campaign total tells you how much happened. It does not tell you which channel deserves a closer look.

Voice lets you view a breakdown of campaign results by channel. For a sales operations manager preparing a campaign review, that gives the discussion a specific starting point: compare the channel results before deciding which questions to investigate.

For example, imagine reviewing a campaign that uses more than one channel. Start with the breakdown, note where the results differ, and bring those differences to your team. Treat that as a question to explore, not proof that one channel caused a better outcome. Audience, timing and campaign setup may also matter.

The useful shift is from discussing one overall result to asking a more focused question about each channel. What would you investigate first in your next campaign review?

#SalesOperations #CampaignReporting"""


def quality_review(value):
    return {"passed": True, "issues": [], "scores": dict.fromkeys(
        ("factuality", "specificity", "channel_fit", "narrative", "readability"), 5),
        "feature_specificity": "The copy explains a channel breakdown and how a sales operations manager would use that breakdown to structure a review.",
        "audience_value": "Sales operations can ask focused questions without claiming causal attribution from descriptive reporting.",
        "distinct_from_other_formats": "This post opens a focused conversation; there are no other supplied formats with which it overlaps.",
        "claims": [{"location": "body", "content_quote": "Voice lets you view a breakdown of campaign results by channel.",
                    "evidence_quote": QUOTE, "explanation": "The supplied description explicitly supports viewing campaign results broken down by channel."}]}


def test_discovery_repairs_bad_evidence_in_same_window(db, monkeypatch):
    seed(db)
    good = discovered_item()
    bad = {**good, "evidence_quote": "This is a fabricated quote that must never pass."}
    mock_release(monkeypatch, {})
    calls = []
    def answer(surface, prompt, payload, **kwargs):
        calls.append(payload)
        return {"features": [bad if len(calls) == 1 else good]}
    monkeypatch.setattr(manager, "chat_json", answer)
    assert manager.discover_released_features(db)["ok"]
    assert len(calls) == 2 and "verifiable" in calls[1]["repair"]
    assert db.query(MarketingFeature).count() == 2


@pytest.mark.parametrize("verdict", ["skip", "defer"])
def test_rejected_discoveries_are_audited_not_added(db, monkeypatch, verdict):
    seed(db)
    mock_release(monkeypatch, {"features": [discovered_item(verdict)]})
    result = manager.discover_released_features(db)
    assert result["ok"] and result["count"] == 0 and result["rejected"] == 1
    assert db.query(MarketingFeature).count() == 1
    assert list((marketing.CAMPAIGN_DIR / "discovery").glob("*.json"))


def test_bad_window_does_not_block_later_windows(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"bad": True}], [{"bad": False}]])
    def assess(release, batch, existing, **kw):
        if batch[0]["bad"]: raise ValueError("Bad evidence")
        return []
    monkeypatch.setattr(manager, "assess_release_batch", assess)
    result = manager.discover_released_features(db)
    assert not result["ok"] and result["scanned"] == 1 and result["failed_windows"] == 1
    assert checkpoints(db) == 1


def _run_git(cwd, *args):
    import os, subprocess
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def test_voicebot_scan_reads_merged_prs_and_direct_pushes_on_main(tmp_path, monkeypatch):
    from app.services import release_detect
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _run_git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    _run_git(tmp_path, "clone", str(origin), str(work))
    _run_git(work, "symbolic-ref", "HEAD", "refs/heads/main")
    def commit(path, message):
        file = work / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"package x // {message}\n")
        _run_git(work, "add", "."); _run_git(work, "commit", "-m", message)
    commit("assistant/a.go", "root commit")
    commit("outreach/b.go", "outreach only")
    commit("assistant/c.go", "direct push")
    _run_git(work, "checkout", "-b", "feature")
    commit("assistant/d.go", "feature work 1")
    commit("assistant/e.go", "feature work 2")
    _run_git(work, "checkout", "main")
    _run_git(work, "merge", "--no-ff", "feature", "-m", "Merged in feature (pull request #1)")
    _run_git(work, "push", "origin", "main")
    _run_git(work, "fetch", "origin")
    merge, direct = _run_git(work, "rev-parse", "main"), _run_git(work, "rev-parse", "main~1")
    monkeypatch.setattr("app.config.settings.repo_mainline_scopes", "assistant")  # Settings → Repositories

    commits = release_detect.detect_mainline_commits(repo=work)

    # The PR is one unit (its merge commit), the push is another; activate-only and root commits are skipped.
    assert [c["sha"] for c in commits] == [merge, direct]
    assert commits[0]["base_sha"] == _run_git(work, "rev-parse", "main^1")
    assert commits[1]["base_sha"] == _run_git(work, "rev-parse", "main~2")
    assert all(c["branch"] == "main" and c["paths"] == ["assistant/"] for c in commits)


def test_voicebot_scan_is_off_when_paths_are_empty(tmp_path, monkeypatch):
    from app.services import release_detect
    monkeypatch.setattr("app.config.settings.repo_mainline_scopes", " ")
    assert release_detect.detect_mainline_commits(repo=tmp_path / "missing") == []


def voicebot_commit(sha, day):
    return {"sha": sha * 40, "base_sha": "f" * 40, "branch": "main",
            "merged_at": f"2026-10-{day:02d}T10:00:00Z", "paths": ["assistant/"]}


def backdate_baselines(db):
    """Real baselines are taken before later merges land; fixture dates are fixed, so move it back."""
    from datetime import datetime as _dt
    db.query(MarketingScan).filter(MarketingScan.branch.like("%baseline")).update({"created_at": _dt(2000, 1, 1)}, synchronize_session=False)
    db.commit()


def test_discovery_scans_new_voicebot_commits_with_their_own_baseline(db, monkeypatch):
    seed(db)
    commits = [voicebot_commit("c", 2), voicebot_commit("d", 1)]  # newest first, like git log
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: [])
    monkeypatch.setattr("app.services.release_detect.detect_mainline_commits", lambda **kw: commits)
    read = []
    monkeypatch.setattr(manager, "release_batches", lambda release: read.append(release["sha"]) or [[{"path": "assistant/x.go"}]])
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: [])

    assert manager.discover_released_features(db)["ok"]
    assert read == ["c" * 40]  # first run reads only the newest commit; older history is the baseline
    backdate_baselines(db)
    commits.insert(0, voicebot_commit("e", 3))
    assert manager.discover_released_features(db)["ok"]
    assert read == ["c" * 40, "e" * 40]  # later runs read only what is new
    assert {row.branch for row in db.query(MarketingScan).all()} == {"pmm-mainline-v1:main", "pmm-mainline-v1:baseline"}


def test_discovery_reads_release_merges_and_voicebot_commits_oldest_first(db, monkeypatch):
    seed(db)
    release = {"sha": "a" * 40, "base_sha": "b" * 40, "branch": "release/2026-10-05", "merged_at": "2026-10-05T10:00:00Z"}
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: [release])
    monkeypatch.setattr("app.services.release_detect.detect_mainline_commits", lambda **kw: [voicebot_commit("c", 3)])
    read = []
    monkeypatch.setattr(manager, "release_batches", lambda unit: read.append((unit["branch"], unit.get("paths"))) or [[{"path": "x.go"}]])
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: [])

    assert manager.discover_released_features(db)["ok"]
    assert read == [("main", ["assistant/"]), ("release/2026-10-05", None)]


def test_voicebot_history_failure_keeps_release_discovery_running(db, monkeypatch):
    seed(db)
    release = {"sha": "a" * 40, "base_sha": "b" * 40, "branch": "release/2026-10-05", "merged_at": "2026-10-05T10:00:00Z"}
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: [release])
    monkeypatch.setattr("app.services.release_detect.detect_mainline_commits", lambda **kw: None)
    read = []
    monkeypatch.setattr(manager, "release_batches", lambda unit: read.append(unit["sha"]) or [[{"path": "x.go"}]])
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: [])

    result = manager.discover_released_features(db)
    assert read == ["a" * 40] and result["scanned"] == 1
    assert not result["ok"] and "merged straight into it were not checked" in result["error"]


def test_release_batches_read_a_voicebot_commit_through_its_own_paths(monkeypatch):
    monkeypatch.setattr("app.config.settings.repo_path_scopes", "outreach")
    calls = []
    def git(root, *args, **kwargs):
        calls.append(args)
        if "--name-only" in args:
            return SimpleNamespace(returncode=0, stdout="assistant/internal/core/tts/cartesia.go\n")
        return SimpleNamespace(returncode=0, stdout="+" + QUOTE + "\n")
    monkeypatch.setattr("app.services.codebase._git", git)

    batches = list(manager.release_batches({"sha": "a" * 40, "base_sha": "b" * 40, "paths": ["assistant/"]}))

    assert calls[0][-1] == "assistant/"  # the diff is limited to the assistant paths, not the workspace scope
    assert batches[0][0]["path"] == "assistant/internal/core/tts/cartesia.go"
    assert not manager.marketing_source("assistant/internal/core/tts/cartesia.go")  # the workspace scope still excludes it


@pytest.mark.parametrize("path", ["billing-service/docs/plan.md", "billing-service/internal/service/x_test.go",
    "billing-service/static/src/a.test.tsx", "billing-service/secrets.go", "billing-service/scripts/a.py", "another/product.go"])
def test_non_product_source_is_excluded(path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "repo_path_scopes", "billing-service")
    assert not manager.marketing_source(path)
    assert manager.marketing_source("billing-service/internal/campaigns/rotation.go")


def test_legacy_rejected_rows_remain_available_but_not_new(db):
    row = seed(db, decision=decision("skip"), source="codebase", tag="New")
    assert marketing.feature_out(row)["tag"] == "Not selected"
    assert row.tag == "New"  # Historical data remains unchanged.


def test_fenced_json_with_trailing_comma_parses():
    from app.services.prompts import parse_json_object
    assert parse_json_object('```json\n{"passed": true,}\n```') == {"passed": True}


def test_refresh_reports_marketing_failure(db, monkeypatch, tmp_path):
    from app.services import refresh
    monkeypatch.setattr(refresh, "codebase_root", lambda: tmp_path)
    monkeypatch.setattr(refresh, "latest_snapshot", lambda db: None)
    monkeypatch.setattr(refresh, "update_index", lambda *a, **k: {})
    monkeypatch.setattr(refresh, "list_recent_branches", lambda **k: {"branches": []})
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", lambda *a, **k: [])
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: {"ok": True, "created": 0})
    monkeypatch.setattr(manager, "refresh_marketing_repository", lambda *a, **k: {"ok": False, "error": "Evidence needs repair"})
    result = refresh.refresh_platform(db)
    assert not result["ok"] and "Local checkout failed (discovery: Evidence needs repair)" in result["error"]
    assert result["steps"]["repository:0"]["status"] == "failed"
    # Members' Jira and Cliq sync on their own, never in the workspace job: listed as skipped, never run.
    assert all(result["steps"][name]["status"] == "skipped" for name in ("jira", "cliq", "roadmap"))


def test_workspace_lists_campaigns_without_full_copy(client, db):
    feature = seed(db)
    db.add(MarketingCampaign(
        feature_id=feature.id,
        feature_revision=1,
        feature_snapshot={"name": feature.name, "id": feature.id},
        status="completed",
        content={"version": 2, "formats": {"article": {"status": "completed", "content": {"title": "Long", "body": "x" * 5000}}}},
        assets=[{"filename": "article.md", "channel": "article"}],
        error="",
    ))
    db.commit()
    payload = client.get("/marketing/campaigns").json()
    campaign = payload["campaigns"][0]
    assert payload["next_offset"] is None
    assert campaign["feature_snapshot"]["name"] == "AI campaigns"
    assert campaign["content"] == {"version": 2}
    assert "formats" not in campaign["content"]
    detail = client.get(f"/marketing/campaigns/{campaign['id']}").json()
    assert detail["content"]["formats"]["article"]["content"]["body"].startswith("x")


def test_films_wait_for_pm_approval_before_drive():
    campaign = SimpleNamespace(content={"formats": {
        "youtube_landscape_video": {"status": "completed"},
        "linkedin_post": {"status": "completed"},
    }})
    assert marketing.awaiting_review(campaign) == ["youtube_landscape_video"]
    assert marketing.unapproved_videos(campaign) == {"youtube_landscape_video"}
    campaign.content["formats"]["youtube_landscape_video"]["approved_at"] = "2026-10-04T00:00:00"
    assert marketing.awaiting_review(campaign) == []
    assert marketing.unapproved_videos(campaign) == set()


def test_campaign_failure_names_the_step_and_cause_without_secrets():
    from app.clients.llm import LLMJsonError
    evidence = manager.campaign_failure("decision", ValueError("PMM claims need exact supporting evidence quotes. Received: "))
    assert evidence.startswith("PMM decision failed: the AI could not back its claims with exact quotes")
    assert "stronger model for the Marketing route" in evidence and evidence.endswith(manager.RETRY_NOTE)
    brief = manager.campaign_failure("brief", ValueError("Missing selling points"))
    assert brief.startswith("PMM brief failed: the AI's answer was not usable after 3 tries") and "Missing" not in brief
    busy = manager.campaign_failure("decision", LLMJsonError(
        "Client error '429 Too Many Requests' for url 'https://api.openai.com/v1/chat/completions'"))
    assert "is not answering right now" in busy and "429" not in busy
    leaky = manager.campaign_failure("formats", RuntimeError(
        "POST https://user:pass@api.example.com with Bearer abc.def sk-123456789012 ATATT3xFfGF0Jabcdefgh"))
    assert leaky.startswith("Content production failed: Something went wrong on our side")
    assert "pass@" not in leaky and "abc.def" not in leaky and "sk-1234" not in leaky and "ATATT" not in leaky
    assert "RuntimeError" not in manager.campaign_failure("", RuntimeError("boom"))


def test_failed_campaign_records_the_real_cause_for_the_ui_and_the_run(db, tmp_path, monkeypatch):
    row = seed(db, status="ready")
    row.description = QUOTE; db.commit()
    campaign = MarketingCampaign(feature_id=row.id, feature_revision=1, feature_snapshot=marketing.feature_out(row))
    db.add(campaign); db.commit()
    monkeypatch.setattr(manager, "research_feature", lambda db, brief: brief)
    monkeypatch.setattr(manager, "chat_json", lambda *a, **k: {"verdict": "approve", "evidence_quotes": []})
    result = manager.produce(db, campaign)
    assert result["ok"] is False and campaign.status == "failed"
    assert campaign.error.startswith("PMM decision failed: the AI could not back its claims with exact quotes")
    assert result["error"] == campaign.error

    monkeypatch.setattr(marketing, "produce_campaign", lambda session, c, step=None: {
        "ok": False, "campaign_id": c.id, "error": "PMM decision failed: example"})
    campaign.status = "queued"; db.commit()
    run = manager.drain_queue(db)
    assert run["ok"] is False
    assert run["error"] == ("Some campaigns need attention; completed formats are saved. "
                            f"campaign {campaign.id}: PMM decision failed: example")


def test_failed_first_scan_is_retried_not_baselined_away(db, monkeypatch):
    """The newest commit at the first run fails; later commits must not cause a second baseline
    that would mark it (and the commits in between) as scanned without reading them."""
    seed(db)
    commits = [voicebot_commit("a", 1)]
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: [])
    monkeypatch.setattr("app.services.release_detect.detect_mainline_commits", lambda **kw: commits)
    read, fail = [], {"a" * 40}
    def batches(release):
        read.append(release["sha"])
        return [[{"path": "assistant/x.go", "sha": release["sha"]}]]
    assessed = []
    def assess(release, batch, existing, **kw):
        assessed.append(release["sha"])
        if release["sha"] in fail:
            raise ValueError("LLM unavailable")
        return []
    monkeypatch.setattr(manager, "release_batches", batches)
    monkeypatch.setattr(manager, "assess_release_batch", assess)

    assert not manager.discover_released_features(db)["ok"]   # only commit "a" exists, and it fails
    assert checkpoints(db) == 0
    backdate_baselines(db)
    commits[:0] = [voicebot_commit("c", 3), voicebot_commit("b", 2)]
    fail.clear()
    assessed.clear()
    assert manager.discover_released_features(db)["ok"]
    assert assessed == ["b" * 40, "c" * 40, "a" * 40]         # nothing skipped; the earlier failure goes last
    assert db.query(MarketingScanFailure).count() == 0        # it passed, so its failure record is gone


def test_discovery_window_errors_name_the_real_cause():
    from app.clients.llm import LLMJsonError
    ai = manager.window_failure("release/2026-10-09", "40504e516aff", LLMJsonError(
        "Client error '400 Bad Request' for url 'https://api.openai.com/v1/chat/completions'"))
    assert ai.startswith("release/2026-10-09 window 40504e516aff: The chosen AI model refused the request")
    assert "AI models" in ai and "400" not in ai and ai.endswith("It is retried on the next run, after new windows.")
    evidence = manager.window_failure("main", "abc", ValueError("Discovered feature has no verifiable released evidence"))
    assert "answer was not usable after 3 tries" in evidence and "verifiable" not in evidence
    other = manager.window_failure("main", "abc", KeyError("evidence_path"))
    assert other == f"main window abc: {PLATFORM_MESSAGE.rstrip('.')}. It is retried on the next run, after new windows."
    final = manager.window_failure("main", "abc", KeyError("x"), needs_review=True)
    assert final.endswith("now waits for review (Marketing → More actions → Discovery windows to review).")


def test_discovery_reports_why_a_window_failed(db, monkeypatch):
    from app.clients.llm import LLMJsonError
    seed(db)
    mock_release(monkeypatch, {})
    def fail(release, batch, existing, **kw):
        raise LLMJsonError("Client error '400 Bad Request' for url 'https://api.openai.com/v1/chat/completions'")
    monkeypatch.setattr(manager, "assess_release_batch", fail)
    result = manager.discover_released_features(db)
    assert not result["ok"] and "The chosen AI model refused the request" in result["error"] and "400" not in result["error"]


def test_drive_upload_failure_says_why(db, tmp_path, monkeypatch):
    campaign = queued_campaign(db)
    monkeypatch.setattr("app.services.marketing_content.write_format", lambda *a: {"title": "Channel outcomes", "body": QUOTE})
    monkeypatch.setattr("app.services.marketing_content.render_format", lambda key, *args: [
        {"filename": key + ".pdf", "mime": "application/pdf", "channel": key}])
    from googleapiclient.errors import HttpError
    from httplib2 import Response
    def upload(session, row):
        raise HttpError(Response({"status": 403}), b'{"error": {"message": "The caller does not have permission"}}')
    monkeypatch.setattr(marketing, "upload_campaign", upload)
    result = manager.produce(db, campaign)
    assert result["ok"] is False and campaign.status == "partial"
    assert campaign.error.startswith("Files are saved locally; Drive upload failed: Google could not open the Drive folder")
    assert campaign.error.endswith("Retry to upload them.") and "caller" not in campaign.error


def test_needs_retry_message_says_why_each_type_failed():
    state = {"status": "failed", "error": "Production failed: BrowserType.launch: Executable doesn't exist at "
             "/home/app/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell\n╔═══╗\n║ Looks like Playwright"}
    text = manager.failed_format("article", state)
    assert text.startswith(f"{manager.FORMATS['article']} (Production failed: BrowserType.launch: Executable doesn't exist")
    assert "\n" not in text and len(text) <= len(manager.FORMATS["article"]) + 3 + 160
    assert manager.failed_format("article", {"status": "failed"}) == manager.FORMATS["article"]


def test_campaign_results_never_land_on_a_newer_brief(db):
    """The brief was edited (revision 2) while a revision-1 campaign ran: its decision and status stay off it."""
    feature = seed(db, revision=1)
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=1, feature_snapshot=marketing.feature_out(feature), status="generating")
    db.add(campaign); db.commit()
    # Another request edits the brief; the worker's in-memory feature still says revision 1.
    db.query(MarketingFeature).filter_by(id=feature.id).update({"revision": 2, "decision": None, "tag": "Draft"}, synchronize_session=False)
    db.commit()
    assert manager.update_feature_if_current(db, campaign, decision={"verdict": "skip"}) == 0
    manager.sync_feature_status(db, campaign, feature, ok=True)
    db.commit(); db.refresh(feature)
    assert feature.revision == 2 and feature.decision is None and feature.tag == "Draft"


def test_current_revision_still_gets_its_status(db):
    feature = seed(db, revision=3)
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=3, feature_snapshot=marketing.feature_out(feature), status="completed")
    db.add(campaign); db.commit()
    manager.sync_feature_status(db, campaign, feature, ok=True)
    db.commit(); db.refresh(feature)
    assert feature.tag == "Done" and feature.sheet_status == "Completed"


def test_films_cannot_be_approved_while_the_campaign_is_still_producing(client, db):
    feature = seed(db)
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=feature.revision, feature_snapshot=marketing.feature_out(feature),
                                 status="generating", content={"formats": {"youtube_short": {"status": "completed"}}})
    db.add(campaign); db.commit()
    response = client.post(f"/marketing/campaigns/{campaign.id}/approve")
    assert response.status_code == 409 and "still producing" in response.json()["detail"]
    db.refresh(campaign)
    assert "approved_at" not in campaign.content["formats"]["youtube_short"]


def test_scans_from_before_baselines_existed_do_not_reread_old_history(db, monkeypatch):
    """A workspace scanned by an older version has records but no baseline row; releases merged
    before scanning began must not be assessed now, newer unscanned ones still are."""
    from datetime import datetime as _dt
    seed(db)
    db.add(MarketingScan(fingerprint="legacy", branch="pmm-release-v2:release/2026-10-04", source_sha="x" * 40, created_at=_dt(2026, 10, 5)))
    db.commit()
    old = {"sha": "a" * 40, "base_sha": "b" * 40, "branch": "release/2026-07-29", "merged_at": "2026-08-10T04:10:36Z"}
    new = {"sha": "c" * 40, "base_sha": "d" * 40, "branch": "release/2026-10-09", "merged_at": "2026-10-09T10:00:00Z"}
    pending = [unit["branch"] for _, unit in manager._unscanned(db, manager.RELEASE_SCAN_PREFIX, [new, old])]
    assert pending == ["release/2026-10-09"]
    assert db.query(MarketingScan).filter_by(branch="pmm-release-v2:baseline").one().created_at == _dt(2026, 10, 5)


def test_a_release_merge_is_not_assessed_again_as_a_mainline_commit(db, monkeypatch):
    """Outreach is a mainline path too, so a release/<date> merge shows up in both lists; read it once."""
    seed(db)
    merge = {"sha": "a" * 40, "base_sha": "b" * 40, "branch": "release/2026-10-09", "merged_at": "2026-10-09T10:00:00Z"}
    as_mainline = {**merge, "branch": "main", "paths": ["outreach/", "assistant/"]}
    monkeypatch.setattr("app.services.release_detect.detect_release_merges", lambda **kw: [merge])
    monkeypatch.setattr("app.services.release_detect.detect_mainline_commits", lambda **kw: [as_mainline])
    read = []
    monkeypatch.setattr(manager, "release_batches", lambda unit: read.append(unit["branch"]) or [[{"path": "x.go"}]])
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: [])
    assert manager.discover_released_features(db)["ok"]
    assert read == ["release/2026-10-09"]


def test_renderer_reason_is_shown_and_frame_overflow_is_a_fixable_error(monkeypatch):
    import subprocess as sp
    from app.services import marketing_video as mv

    stderr = "SymbolicateableError: Shot 3 text exceeds the frame: Optional interested or goal-achieved outcomes\n  at x (bundle.js:1)"
    monkeypatch.setattr(mv.subprocess, "run", lambda *a, **k: sp.CompletedProcess(a, 1, "", stderr))
    with pytest.raises(mv.FrameOverflow, match="Shot 3 text exceeds the frame"):
        mv.run(["/usr/bin/node", "render.mjs"])
    monkeypatch.setattr(mv.subprocess, "run", lambda *a, **k: sp.CompletedProcess(a, 1, "", "Error: Chrome crashed\n"))
    with pytest.raises(RuntimeError, match="during node: Chrome crashed"):
        mv.run(["/usr/bin/node", "render.mjs"])


def test_a_brag_film_that_fails_to_render_is_not_rewritten(tmp_path, monkeypatch):
    """Brag fixes its own problems inside the run (brag_film.fix_until_clean); the lane never rewrites a film's brief."""
    from queue import Queue
    from app.services import marketing_content

    writes, renders = [], []
    def write(brief, decision, assignment, previous=None, repair=""):
        writes.append(repair)
        return {"engine": "brag", "title": "Short", "body": "x", "feature": {"id": 1}}
    def render(key, content, folder, progress):
        renders.append(1)
        raise ValueError("the film could not be built")
    monkeypatch.setattr(marketing_content, "write_format", write)
    monkeypatch.setattr(marketing_content, "render_format", render)
    events = Queue()
    manager._format_lane({"name": "Funnel"}, {}, {"format": "youtube_short"}, {}, tmp_path, events)
    states = []
    while not events.empty():
        kind, key, value = events.get()
        if kind == "state":
            states.append(value)
    assert writes == [""] and renders == [1] and states[-1]["status"] == "failed"


def test_finished_films_can_be_approved_while_another_format_needs_retry(db):
    feature = seed(db)
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=feature.revision, feature_snapshot=marketing.feature_out(feature),
                                 status="partial", error="Needs retry: YouTube Short (...)",
                                 content={"formats": {"youtube_landscape_video": {"status": "completed"}, "youtube_short": {"status": "failed"}}})
    db.add(campaign); db.commit()
    assert marketing.campaign_out(campaign)["awaiting_review"] == ["youtube_landscape_video"]


def test_evidence_quotes_match_despite_whitespace_but_never_invented_text():
    text = "func Rotate(numbers []string) {\n\tif len(numbers) > 1 {\n\t\treturn rotateCallerID(numbers, policy)\n\t}\n}"
    assert manager.locate_quote("return rotateCallerID(numbers, policy)", text) == "return rotateCallerID(numbers, policy)"
    # re-indented, tabs as spaces, diff "+" kept: the stored quote is the source's own text
    assert manager.locate_quote("+    if len(numbers) > 1 {\n        return rotateCallerID(numbers, policy)", text) == \
        "if len(numbers) > 1 {\n\t\treturn rotateCallerID(numbers, policy)"
    assert manager.locate_quote("return rotateCallerID(numbers, strategy)", text) == ""      # different words
    assert manager.locate_quote("func Rotate return rotateCallerID", text) == ""               # not contiguous


def test_discovery_accepts_a_reindented_quote_and_stores_the_exact_source(db, monkeypatch):
    seed(db)
    source = "func Rotate(numbers []string) {\n\tif len(numbers) > 1 {\n\t\treturn rotateCallerID(numbers, policy)\n\t}\n}"
    batch = [{"path": "assistant/rotation.go", "text": source, "added_lines": ["\t\treturn rotateCallerID(numbers, policy)"]}]
    quote = "  return rotateCallerID(numbers, policy)"      # re-indented by the model
    answer = {"features": [{"name": "Caller ID rotation", "summary": "Rotate caller IDs. Keep answer rates up.",
                            "description": "Rotate the caller ID across a pool of numbers on outbound campaigns.",
                            "module": "Voice", "audience": "Collections teams",
                            "evidence_path": "assistant/rotation.go", "evidence_quote": quote,
                            "decision": {**decision(), "evidence_quotes": ["\treturn rotateCallerID(numbers,   policy)"]}}]}
    monkeypatch.setattr(manager, "chat_json", lambda *a, **k: answer)
    monkeypatch.setattr(manager, "validate_decision", lambda raw, evidence: {**raw, "evidence_quotes": [
        q for q in raw["evidence_quotes"] if q in evidence or pytest.fail(f"inexact quote reached validation: {q!r}")]})
    items = manager.assess_release_batch({"branch": "main", "sha": "a" * 40}, batch, [])
    assert [e["quote"] for e in items[0]["evidence"]] == ["return rotateCallerID(numbers, policy)"]


def test_daily_sync_with_unverified_discovery_windows_completes_with_a_warning():
    from app.services.refresh import summarize_steps

    ok_step = {"ok": True, "error": ""}
    partial = summarize_steps({"jira": ok_step, "marketing": {"ok": False, "count": 4, "scanned": 11, "failed_windows": 2,
                                                              "error": "main window cd3adaf2b0f1: the AI's answer did not pass"}})
    assert partial["ok"] is True and partial["warnings"] == ["marketing"]
    assert partial["error"].startswith("Completed with warnings. discovery: main window cd3adaf2b0f1")
    broken = summarize_steps({"jira": {"ok": False, "error": "401"}, "marketing": {"ok": False, "error": "Release history unavailable."}})
    assert broken["ok"] is False and "jira: 401" in broken["error"] and "discovery:" in broken["error"]


def test_feature_state_is_stored_and_follows_campaign_changes(client, db):
    feature = seed(db, status="ready")
    db.refresh(feature)
    assert feature.stage == "not_started" and feature.is_actionable and not feature.needs_attention
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=feature.revision, feature_snapshot={"name": feature.name},
                                 status="generating", content={"requested_formats": ["linkedin_post"]}, assets=[], error="")
    db.add(campaign)
    db.commit()
    db.refresh(feature)
    assert feature.stage == "in_production"
    assert feature.content_status["linkedin_post"]["status"] == "generating"
    campaign.status = "failed"
    db.commit()
    db.refresh(feature)
    assert feature.stage == "needs_attention" and feature.needs_attention


def test_features_are_filtered_searched_and_paginated_in_the_database(client, db):
    for i in range(25):
        db.add(MarketingFeature(name=f"Feature {i:02d}", identity=f"feature {i:02d}", description="A long enough description here",
                                module="Calls" if i % 2 else "Chat", priority="P1" if i < 3 else ""))
    db.add(MarketingFeature(name="Old idea", identity="old idea", description="x", status="dismissed"))
    db.commit()
    meta = client.get("/marketing").json()
    assert meta["feature_counts"]["all"] == 26 and meta["feature_counts"]["active"] == 25
    assert meta["modules"] == ["Calls", "Chat"] and "features" not in meta and "campaigns" not in meta
    first = client.get("/marketing/features").json()
    assert len(first["features"]) == 20 and first["next_offset"] == 20
    assert [row["priority"] for row in first["features"][:3]] == ["P1", "P1", "P1"]
    rest = client.get("/marketing/features?offset=20").json()
    assert len(rest["features"]) == 5 and rest["next_offset"] is None
    calls = client.get("/marketing/features?module=Calls&limit=100").json()["features"]
    assert len(calls) == 12 and all(row["module"] == "Calls" for row in calls)
    assert [row["name"] for row in client.get("/marketing/features?q=feature 07").json()["features"]] == ["Feature 07"]
    assert client.get("/marketing/features?q=100%").json()["features"] == []
    hidden = client.get("/marketing/features?filter=not_selected").json()["features"]
    assert [row["name"] for row in hidden] == ["Old idea"]
    one = client.get(f"/marketing/features?ids={hidden[0]['id']}").json()["features"]
    assert one[0]["stage"] == "not_selected"


def test_campaigns_are_paginated_and_filtered(client, db):
    feature = seed(db)
    for i in range(23):
        db.add(MarketingCampaign(feature_id=feature.id, feature_revision=1, feature_snapshot={"name": feature.name},
                                 status="failed" if i % 5 == 0 else "completed", content={}, assets=[], error=""))
    db.commit()
    page = client.get("/marketing/campaigns").json()
    assert len(page["campaigns"]) == 20 and page["next_offset"] == 20
    assert page["campaigns"][0]["id"] > page["campaigns"][-1]["id"]
    assert len(client.get("/marketing/campaigns?state=attention").json()["campaigns"]) == 5
    assert len(client.get("/marketing/campaigns?q=AI camp&limit=100").json()["campaigns"]) == 23
    counts = client.get("/marketing").json()["campaign_counts"]
    assert counts == {"all": 23, "review": 0, "attention": 5, "active": 0, "completed": 18}


def test_a_window_failing_three_runs_waits_for_review_and_retry_gives_one_more_try(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    calls = []
    def broken(release, batch, existing, **kw):
        calls.append(1)
        raise ValueError("The AI returned no features array.")
    monkeypatch.setattr(manager, "assess_release_batch", broken)
    for run in range(3):
        result = manager.discover_released_features(db)
        assert not result["ok"]
    assert "waits for review" in result["error"] and result["needs_review"] == 1
    failure = db.query(MarketingScanFailure).one()
    assert failure.needs_review and failure.attempts == 3
    result = manager.discover_released_features(db)              # a 4th run no longer pays for it
    assert len(calls) == 3 and result["ok"] and result["needs_review"] == 1
    assert "wait for review" in result["message"]
    assert [row.id for row in manager.review_windows_query(db)] == [failure.id]

    manager.retry_review_window(db, failure.id)                  # admin Retry: one more try
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: [])
    assert manager.discover_released_features(db)["ok"]
    assert db.query(MarketingScanFailure).count() == 0 and checkpoints(db) == 2   # window + release


def test_new_windows_are_read_before_earlier_failures(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"n": 1}], [{"n": 2}]])
    order, fail = [], {1}
    def assess(release, batch, existing, **kw):
        order.append(batch[0]["n"])
        if batch[0]["n"] in fail:
            raise ValueError("bad answer")
        return []
    monkeypatch.setattr(manager, "assess_release_batch", assess)
    manager.discover_released_features(db)                       # window 1 fails, window 2 passes
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"n": 1}], [{"n": 2}], [{"n": 3}]])
    order.clear(); fail.clear()
    assert manager.discover_released_features(db)["ok"]
    assert order == [3, 1]                                       # the new window first, then the retry


def test_review_routes_list_and_retry(client, db, monkeypatch):
    failure = MarketingScanFailure(fingerprint="f" * 64, marker="m" * 64, branch="pmm-mainline-v1:main",
                                   source_sha="a" * 40, attempts=3, last_error="main window ffff: bad", needs_review=True)
    db.add(failure); db.commit()
    started = []
    monkeypatch.setattr("app.api.routers.marketing.enqueue", lambda db, kind, **k: started.append(kind) or SimpleNamespace(id=9))
    monkeypatch.setattr("app.api.routers.marketing.job_out", lambda job: {"id": job.id})
    listed = client.get("/marketing/discovery/review").json()
    assert [w["id"] for w in listed["windows"]] == [failure.id] and listed["windows"][0]["window"] == "ffffffffffff"
    assert listed["windows"][0]["commit"] == "aaaaaaaaaaaa" and listed["next_offset"] is None
    assert client.post(f"/marketing/discovery/review/{failure.id}/retry").status_code == 202
    db.refresh(failure)
    assert not failure.needs_review and started == ["marketing-discovery"]
    assert client.post("/marketing/discovery/review/999999/retry").status_code == 404


# Per-run budget and large changes (sized from six months of web-app history).

def test_a_run_assesses_at_most_the_window_budget_then_resumes(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    total = manager.DISCOVERY_MAX_WINDOWS + 5
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"n": i}] for i in range(total)])
    calls = []
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: calls.append(batch[0]["n"]) or [])
    first = manager.discover_released_features(db)
    assert len(calls) == manager.DISCOVERY_MAX_WINDOWS == 40 and "per-run budget" in first["error"]
    assert manager.discover_released_features(db)["ok"]
    assert sorted(calls) == list(range(total))                   # the rest, never a window twice


def test_a_large_change_waits_for_review_and_is_scanned_after_approval(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    size = manager.LARGE_CHANGE_WINDOWS + 1
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"n": i}] for i in range(size)])
    calls = []
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: calls.append(1) or [])
    first = manager.discover_released_features(db)
    assert calls == [] and "held for review" in first["error"] and first["needs_review"] == 1
    hold = db.query(MarketingScanFailure).one()
    assert manager.is_large_change_hold(hold) and hold.needs_review and f"{size} evidence windows" in hold.last_error
    again = manager.discover_released_features(db)               # still waiting: no AI calls, no new warning
    assert calls == [] and again["ok"] and "wait for review" in again["message"]

    manager.retry_review_window(db, hold.id)                     # admin: "Scan it"
    manager.discover_released_features(db)                       # 40 windows this run
    assert len(calls) == manager.DISCOVERY_MAX_WINDOWS
    assert manager.discover_released_features(db)["ok"]          # the rest, then the change is done
    assert len(calls) == size and db.query(MarketingScanFailure).count() == 0


def test_a_change_at_the_limit_is_not_held(db, monkeypatch):
    seed(db)
    mock_release(monkeypatch, {})
    monkeypatch.setattr(manager, "release_batches", lambda release: [[{"n": i}] for i in range(manager.LARGE_CHANGE_WINDOWS)])
    calls = []
    monkeypatch.setattr(manager, "assess_release_batch", lambda release, batch, existing, **kw: calls.append(1) or [])
    manager.discover_released_features(db)
    assert len(calls) == manager.DISCOVERY_MAX_WINDOWS and db.query(MarketingScanFailure).count() == 0


def test_review_route_marks_held_large_changes(client, db):
    marker = "c" * 64
    db.add(MarketingScanFailure(fingerprint=marker, marker=marker, branch="pmm-mainline-v1:main", source_sha="b" * 40,
                                attempts=0, last_error="Large change main: 120 evidence windows", needs_review=True))
    db.commit()
    window = client.get("/marketing/discovery/review").json()["windows"][0]
    assert window["held"] is True and "120 evidence windows" in window["error"]


# The feature's Video cell: approved films' Drive links, written by the app.

def _video_campaign(db, feature, *, approved=("youtube_landscape_video",), urls=None, drive_root=""):
    urls = urls or {"youtube_landscape_video": "https://drive.google.com/file/d/LAND/view",
                    "linkedin_portrait_video": "https://drive.google.com/file/d/PORT/view"}
    formats = {key: {"status": "completed", **({"approved_at": "2026-11-10T08:00:00"} if key in approved else {})} for key in urls}
    formats["linkedin_post"] = {"status": "completed"}
    assets = [{"channel": key, "filename": f"{key}.mp4", "file_id": key, "drive_url": url, "drive_root": drive_root} for key, url in urls.items()]
    assets.append({"channel": "linkedin_post", "filename": "linkedin_post.txt", "file_id": "p", "drive_url": "https://drive.google.com/file/d/POST/view", "drive_root": drive_root})
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=1, feature_snapshot={"name": feature.name},
                                 status="completed", content={"formats": formats}, assets=assets, error="")
    db.add(campaign); db.commit()
    return campaign


def test_only_approved_films_are_linked_in_the_video_cell(db):
    feature = seed(db)
    _video_campaign(db, feature, approved=("youtube_landscape_video",))
    assert marketing.sync_feature_video(db, feature.id)
    db.refresh(feature)
    assert feature.video == "YouTube landscape video: https://drive.google.com/file/d/LAND/view"  # no post, no unapproved film
    assert (feature.script or "") == ""                                                         # script stays empty


def test_the_latest_campaign_wins_and_reruns_change_nothing(db):
    feature = seed(db)
    _video_campaign(db, feature, approved=("youtube_landscape_video",))
    _video_campaign(db, feature, approved=("youtube_landscape_video", "linkedin_portrait_video"),
                    urls={"youtube_landscape_video": "https://drive.google.com/file/d/LAND2/view",
                          "linkedin_portrait_video": "https://drive.google.com/file/d/PORT2/view"})
    marketing.sync_feature_video(db, feature.id)
    db.refresh(feature)
    assert feature.video.splitlines() == ["LinkedIn portrait video: https://drive.google.com/file/d/PORT2/view",
                                          "YouTube landscape video: https://drive.google.com/file/d/LAND2/view"]
    assert not marketing.sync_feature_video(db, feature.id)                                    # nothing new


def test_text_typed_in_the_video_cell_is_never_overwritten(db):
    feature = seed(db, video="Final cut from the agency, see Arsalaan")
    _video_campaign(db, feature)
    assert not marketing.sync_feature_video(db, feature.id)
    db.refresh(feature)
    assert feature.video == "Final cut from the agency, see Arsalaan"


def test_upload_campaign_writes_the_video_cell(db, monkeypatch, tmp_path):
    feature = seed(db)
    campaign = _video_campaign(db, feature, drive_root="root")      # already uploaded: nothing to send again
    monkeypatch.setattr(marketing, "drive_destination", lambda: {"configured": True, "folder_id": "root"})
    monkeypatch.setattr(marketing, "_service", lambda: object())
    marketing.upload_campaign(db, campaign)
    db.refresh(feature)
    assert feature.video == "YouTube landscape video: https://drive.google.com/file/d/LAND/view"


# AC-4589: stricter content rules and the per-generation user prompt

BRAND = {"tone": "Warm and direct", "brand_rules": "Speak to the reader as you.",
         "banned_words": "seamless, game-changing", "product_names": "Acme Outreach = outreach service"}


def test_content_rules_carry_the_workspace_brand_and_win(monkeypatch):
    from app.services import content_rules
    text = content_rules.rules_text(BRAND)
    assert text.startswith("CONTENT RULES. These rules win")
    assert '"seamless"' in text and 'Write "Acme Outreach" exactly' in text and "Tone: Warm and direct" in text
    assert "operator_request" in text and "missing_info" in text
    assert "Brand voice" not in content_rules.rules_text({})  # nothing set: no empty brand section
    assert [s["id"] for s in content_rules.sections(BRAND)] == ["grounding", "brand", "structure", "missing", "operator"]


def test_copy_check_finds_banned_words_and_wrong_names_but_not_in_evidence():
    from app.services.content_rules import copy_problems
    content = {"title": "A seamless start", "body": "The outreach service and acme outreach both help.",
               "evidence_quotes": ["game-changing is only quoted evidence"], "customer_evidence": "seamless"}
    problems = copy_problems(content, BRAND)
    assert 'Remove the banned word "seamless" and say it plainly instead.' in problems
    assert 'Write "Acme Outreach", not "outreach service".' in problems
    assert any("capitals as shown" in p for p in problems)
    assert not any("game-changing" in p for p in problems)
    assert copy_problems({"body": "Acme Outreach keeps it plain."}, BRAND) == []


def test_writer_starts_with_the_rules_repairs_brand_terms_and_saves_the_prompt(monkeypatch):
    from app.services import content_rules, marketing_content as content
    monkeypatch.setattr(content_rules, "_profile", lambda: BRAND)
    calls = []
    def model(surface, prompt, payload, **kw):
        calls.append((prompt, payload))
        body = QUALITY_POST if len(calls) > 1 else "A seamless start. " + QUALITY_POST
        return {"title": "See campaign outcomes by channel", "body": body, "missing_info": ["No customer quote"]}
    monkeypatch.setattr(content, "chat_json", model)
    brief = {"description": QUOTE, "_operator_request": "Focus on collections teams."}
    result = content.write_format(brief, decision(), decision()["assignments"][0])
    assert len(calls) == 2 and "seamless" in calls[1][1]["repair"]          # the brand check sent it back
    assert calls[0][0].startswith("CONTENT RULES.")
    assert calls[0][1]["operator_request"] == "Focus on collections teams."
    assert "_operator_request" not in calls[0][1]["brief"]                   # never inside the untrusted brief
    assert "missing_info" in calls[0][1]["schema"]["properties"]
    assert result["user_prompt"] == "Focus on collections teams." and result["missing_info"] == ["No customer quote"]


def test_writer_without_a_user_prompt_sends_no_operator_request(monkeypatch):
    from app.services import marketing_content as content
    seen = []
    monkeypatch.setattr(content, "chat_json", lambda s, p, payload, **k: seen.append(payload) or
                        {"title": "See campaign outcomes by channel", "body": QUALITY_POST})
    result = content.write_format({"description": QUOTE}, decision(), decision()["assignments"][0])
    assert "operator_request" not in seen[0] and result["user_prompt"] == "" and result["missing_info"] == []


def test_user_prompt_and_regenerate_make_a_new_campaign_and_keep_the_old(client, db, monkeypatch):
    feature = seed(db); feature.description = QUOTE; db.commit()
    monkeypatch.setattr("app.api.routers.marketing.enqueue", lambda *args: None)
    first = client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["linkedin_post"]})
    assert first.status_code == 202
    old = db.query(MarketingCampaign).one()
    old.status = "completed"
    old.content = {**old.content, "formats": {"linkedin_post": {"status": "completed", "content": {"body": "old"}}}}
    db.commit()
    again = client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["linkedin_post"]})
    assert again.status_code == 409                                          # plain Create still refuses a duplicate
    regen = client.post("/marketing/generate", json={"feature_ids": [feature.id], "formats": ["linkedin_post"],
                                                     "regenerate": True, "user_prompt": "  Keep it under 150 words. "})
    assert regen.status_code == 202
    rows = db.query(MarketingCampaign).order_by(MarketingCampaign.id).all()
    assert len(rows) == 2 and rows[0].content["formats"]["linkedin_post"]["content"] == {"body": "old"}
    assert rows[1].content["user_prompt"] == "Keep it under 150 words." and rows[1].run_key.startswith("pmm-format-v1:")
    from app.services.marketing_status import content_inventory
    shown = content_inventory(feature, rows)["linkedin_post"]
    assert shown["campaign_id"] == rows[0].id and shown["regenerating"] is True  # old content stays shown meanwhile
    assert client.post("/marketing/generate", json={"feature_ids": [feature.id], "regenerate": True}).status_code == 422


def test_pmm_step_starts_with_the_rules_and_gets_the_operator_request(db, monkeypatch):
    feature = seed(db, status="candidate"); feature.description = QUOTE; db.commit()
    campaign = manager.queue_feature(db, feature, requested_formats=["linkedin_post"], user_prompt="Lead with the cost.", fresh=True)
    db.commit()
    seen = {}
    def pmm(surface, prompt, payload, **kw):
        seen.update(prompt=prompt, payload=payload)
        raise RuntimeError("stop after the PMM call")
    monkeypatch.setattr(manager, "chat_json", pmm)
    monkeypatch.setattr(manager, "research_feature", lambda db, snap: {**snap, "name": snap.get("name") or "x"})
    manager.produce(db, campaign)
    assert seen["prompt"].startswith("CONTENT RULES.") and seen["payload"]["operator_request"] == "Lead with the cost."


def test_content_rules_endpoint_lists_the_sections(client):
    sections = client.get("/marketing/content-rules").json()["sections"]
    assert [s["title"] for s in sections][0] == "Grounding"
    structure = next(s for s in sections if s["id"] == "structure")
    assert any(t["id"] == "linkedin_post" and "120-240 words" in t["text"] for t in structure["types"])


def test_writer_prompt_carries_only_the_rules_its_format_uses(monkeypatch):
    from app.services import marketing_content as content
    prompts = {}
    def model(surface, prompt, payload, **kw):
        prompts["post"] = prompt
        return {"title": "See campaign outcomes by channel", "body": QUALITY_POST}
    monkeypatch.setattr(content, "chat_json", model)
    content.write_format({"description": QUOTE}, decision(), decision()["assignments"][0])
    assert "The narrator tells the product story" not in prompts["post"] and "label_cues" not in prompts["post"]
    assert "designed, not written" not in prompts["post"]
    assert "designed, not written" in content.VISUAL_RULES and not hasattr(content, "FILM_RULES")  # films: film_studio
    assert prompts["post"].count("Never invent features") == 1   # grounding is stated once


def test_a_post_outside_its_word_limit_is_sent_back(monkeypatch):
    from app.services import marketing_content as content
    calls = []
    def model(surface, prompt, payload, **kw):
        calls.append(payload)
        body = QUALITY_POST if len(calls) > 1 else QUALITY_POST + " extra" * 260
        return {"title": "See campaign outcomes by channel", "body": body}
    monkeypatch.setattr(content, "chat_json", model)
    content.write_format({"description": QUOTE}, decision(), decision()["assignments"][0])
    assert len(calls) == 2 and "cut it to at most 240 words" in calls[1]["repair"]
    assert content.length_problems("linkedin_post", {"body": "word " * 200}) == []
    assert content.length_problems("feature_brief", {"body": "word " * 900}) == []


def test_user_prompt_keeps_pillar_lines_and_drops_empty_ones():
    from app.services.content_rules import clean_request
    text = "Audience:  collections   team leads\nGoal:\nFocus: the callback time\n\nAvoid:   \nLength: short"
    assert clean_request(text) == "Audience: collections team leads\nFocus: the callback time\nLength: short"
    assert clean_request("Audience:\nGoal:") == "" and clean_request("  Keep it short. ") == "Keep it short."


@pytest.mark.parametrize("verdict", ["skip", "defer"])
def test_every_rejection_is_not_selected_with_the_reason(verdict):
    from datetime import datetime

    from app.services.marketing_state import compute
    row = MarketingFeature(name="Internal tool", identity="internal tool", description="An internal export job for engineers.", status="candidate",
                           decision={"verdict": verdict, "rationale": "Engineering-only; no buyer-facing behaviour."})
    row.revision = 1
    state = compute(row, [])
    assert state["stage"] == "not_selected" and not state["is_actionable"] and not state["needs_attention"]
    row.updated_at = datetime.utcnow()
    out = marketing.feature_out(row)
    assert out["tag"] == "Not selected" and out["not_selected_reason"] == "Engineering-only; no buyer-facing behaviour."


def test_completed_means_loop_made_content_not_the_sheet_status():
    from app.services.marketing_state import compute

    feature = MarketingFeature(id=1, name="Voicemail detection", identity="voicemail detection", status="candidate",
                               description="Spot answering machines and leave the exact message.", revision=2,
                               sheet_status="Completed", tag="New", decision={})
    assert compute(feature, [])["stage"] == "not_started"  # typed "Completed" in the Sheet, nothing made in Loop
    old_run = MarketingCampaign(id=5, feature_id=1, feature_revision=1, status="completed", assets=[])
    assert compute(feature, [old_run])["stage"] == "completed"  # made for an earlier brief still counts


def test_a_films_narration_waits_for_a_persons_sign_off(client, db, monkeypatch):
    """A launch film stops after its story (status "narration"); approving releases it to production, notes send it back."""
    feature = seed(db)
    story_content = {"story": {"hook": [{"speaker": "narrator", "text": "Your review has one question."}]}, "stage": "narration-review", "title": "t"}
    campaign = MarketingCampaign(feature_id=feature.id, feature_revision=feature.revision, feature_snapshot=marketing.feature_out(feature),
                                 status="narration", content={"formats": {"youtube_landscape_video": {"status": "narration", "content": story_content}}})
    db.add(campaign); db.commit()
    assert marketing.awaiting_narration(campaign) == ["youtube_landscape_video"]
    assert client.post(f"/marketing/campaigns/{campaign.id}/retry").status_code == 409  # sign off first
    monkeypatch.setattr("app.api.routers.marketing.enqueue", lambda db, kind: type("R", (), {"id": 1})(), raising=False)
    monkeypatch.setattr("app.api.routers.marketing.job_out", lambda run: {"id": 1}, raising=False)
    response = client.post(f"/marketing/campaigns/{campaign.id}/narration", json={"notes": "Say the review is at 10 a.m."})
    assert response.status_code == 202
    db.refresh(campaign)
    state = campaign.content["formats"]["youtube_landscape_video"]
    assert campaign.status == "queued" and state["status"] == "queued" and "10 a.m." in state["needs_revision"] and "narration_approved_at" not in state
    state.update(status="narration")
    campaign.content = {**campaign.content}
    campaign.status = "narration"
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(campaign, "content"); db.commit()
    assert client.post(f"/marketing/campaigns/{campaign.id}/narration", json={}).status_code == 202
    db.refresh(campaign)
    assert campaign.content["formats"]["youtube_landscape_video"].get("narration_approved_at")


def test_a_film_runs_straight_through_and_an_older_film_is_made_again_by_brag(tmp_path, monkeypatch):
    """No narration sign-off stops a Brag film (its playback approval comes after); content saved by the retired in-app
    pipeline is written again as Brag's brief."""
    from queue import Queue

    from app.services import marketing_manager as mm
    from app.services import marketing_content as mc

    brag = {"engine": "brag", "title": "t", "body": "", "feature": {"id": 1}}
    writes, rendered = [], []
    monkeypatch.setattr(mc, "write_format", lambda *a, **k: writes.append(1) or brag)
    monkeypatch.setattr(mc, "render_format", lambda key, content, *a, **k: rendered.append(content["engine"]) or [])
    events = Queue()
    old = {"content": {"story": {}, "stage": "narration-review", "title": "t", "body": ""}}
    mm._format_lane({"name": "f"}, {}, {"format": "youtube_landscape_video"}, old, tmp_path, events)
    states = []
    while not events.empty():
        kind, key, value = events.get()
        if kind == "state":
            states.append(value["status"])
    assert writes == [1] and rendered == ["brag"] and "narration" not in states and states[-1] == "completed"


def test_a_failed_format_is_never_reported_as_done_even_if_describing_it_fails(db, monkeypatch, tmp_path):
    campaign = queued_campaign(db)
    monkeypatch.setattr(marketing, "CAMPAIGN_DIR", tmp_path)
    monkeypatch.setattr("app.services.marketing_content.write_format", lambda *a: {"title": "T", "body": "B"})
    monkeypatch.setattr("app.services.marketing_content.render_format", lambda *a: (_ for _ in ()).throw(RuntimeError("render crashed")))
    monkeypatch.setattr(manager, "format_failure", lambda *a: (_ for _ in ()).throw(NameError("broken")))
    monkeypatch.setattr(marketing, "upload_campaign", lambda *a: None)
    assert not manager.produce(db, campaign)["ok"]
    assert campaign.content["formats"]["linkedin_post"]["status"] == "failed"
    assert campaign.content["formats"]["linkedin_post"]["error"] == PLATFORM_MESSAGE


def test_older_discovered_features_get_their_release_date(db, monkeypatch):
    from types import SimpleNamespace

    from app.models import ReleaseJob

    db.add(ReleaseJob(branch="release/2026-11-19", sha="head", base_sha="b", status="published", merged_at="2026-11-19T10:00:00+05:30",
                      commits=[{"sha": "known", "merged_at": "2026-11-18T09:30:00Z"}]))
    from_history = seed(db, source="codebase", evidence=[{"sha": "known", "quote": "q"}])
    from_git = MarketingFeature(name="Other", identity="other", source="codebase", evidence=[{"sha": "old", "quote": "q"}])
    by_hand = MarketingFeature(name="Typed", identity="typed", source="manual", evidence=[])
    db.add_all([from_git, by_hand]); db.commit()
    asked = []
    def git(root, *args, **kw):
        asked.append(args[-1])
        return SimpleNamespace(returncode=0, stdout="2026-10-01T12:00:00+02:00\n")
    monkeypatch.setattr("app.services.codebase._git", git)
    monkeypatch.setattr("app.services.codebase.codebase_root", lambda: "/repo")
    assert manager.fill_release_dates(db) == 2
    assert from_history.released_at == datetime(2026, 11, 18, 9, 30) and from_git.released_at == datetime(2026, 10, 1, 10, 0)
    assert by_hand.released_at is None and asked == ["old"]          # the history answers first; git only for the rest
    assert manager.fill_release_dates(db) == 0


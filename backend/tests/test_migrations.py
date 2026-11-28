"""Data migrations, run on a scratch SQLite database (Postgres-only steps are skipped there)."""

from alembic import command
import sqlalchemy as sa
from sqlalchemy import create_engine, text

from app.database import alembic_config


def _db(tmp_path):
    url = f"sqlite:///{tmp_path / 'migrate.sqlite3'}"
    return url, alembic_config(url), create_engine(url)


def test_briefing_runs_move_into_runs_and_keep_their_insights(tmp_path):
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0012")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        c.execute(text("INSERT INTO pipeline_runs (id, status, trigger, window_start, window_end, jira_count, cliq_count, relevant_cliq_count, "
                       "change_count, insight_count, error, started_at, finished_at, attempt, dead_letter, workspace_id) VALUES "
                       "(7, 'completed', 'schedule', '2026-10-14 09:00:00', '2026-10-15 09:00:00', 4, 9, 3, 2, 1, '', "
                       "'2026-10-15 03:30:00', '2026-10-15 03:31:00', 1, 0, 1), "
                       "(8, 'running', 'manual', NULL, NULL, 0, 0, 0, 0, 0, '', '2026-10-15 04:00:00', NULL, 1, 0, 1)"))
        c.execute(text("INSERT INTO pm_insights (run_id, type, title, description, action, action_type, confidence, issue_key, sources, why, "
                       "created_at, workspace_id) VALUES (7, 'risk', 'Late', '', '', '', 'HIGH', '', '[]', '', '2026-10-15', 1)"))
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        rows = c.execute(text("SELECT id, status, kind, result, error FROM runs WHERE kind = 'briefing-run' ORDER BY id")).fetchall()
        assert [r.status for r in rows] == ["completed", "failed"]
        assert '"jira_count": 4' in rows[0].result and rows[1].error == "stale run"
        assert c.execute(text("SELECT run_id FROM pm_insights")).scalar() == rows[0].id
        assert "pipeline_runs" not in [r[0] for r in c.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'"))]


def test_local_time_columns_are_converted_to_utc(tmp_path):
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0011")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        c.execute(text("INSERT INTO llm_usage (surface, model, prompt_tokens, completion_tokens, total_tokens, created_at, workspace_id) "
                       "VALUES ('s', 'm', 0, 0, 0, '2026-10-15 16:00:00', 1)"))
    command.upgrade(cfg, "0012")
    with engine.begin() as c:
        assert str(c.execute(text("SELECT created_at FROM llm_usage")).scalar()).startswith("2026-10-15 10:30:00")
    command.downgrade(cfg, "0011")
    with engine.begin() as c:
        assert str(c.execute(text("SELECT created_at FROM llm_usage")).scalar()).startswith("2026-10-15 16:00:00")


def test_copilot_turns_and_duplicate_signals_migrate(tmp_path):
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0013")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        c.execute(text("""INSERT INTO copilot_threads (turns, updated_at, workspace_id) VALUES ('[{"role": "user", "text": "hi", "plan_id": 3}]', '2026-10-15', 1)"""))
        for i, starred in enumerate([0, 1, 0]):
            c.execute(text("INSERT INTO competitor_signals (competitor_id, competitor_name, source, title, summary, url, tag, ask_eng, content_hash, "
                           "seen_at, raw_excerpt, starred, workspace_id) VALUES (5, 'R', 'blog', :t, '', '', '', '', 'h1', '2026-10-15', '', :s, 1)"),
                      {"t": f"dup {i}", "s": starred})
        c.execute(text("INSERT INTO competitor_signals (competitor_id, competitor_name, source, title, summary, url, tag, ask_eng, content_hash, "
                       "seen_at, raw_excerpt, starred, workspace_id) VALUES (5, 'R', 'manual', 'no hash', '', '', '', '', '', '2026-10-15', '', 0, 1)"))
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("SELECT role, text, plan_id FROM copilot_messages")).fetchall() == [("user", "hi", 3)]
        titles = sorted(r[0] for r in c.execute(text("SELECT title FROM competitor_signals")))
        assert titles == ["dup 1", "no hash"]  # the starred copy and the unhashed row stay
    command.downgrade(cfg, "0013")
    command.upgrade(cfg, "head")


def test_personal_data_goes_to_the_first_owner(tmp_path):
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0014")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        c.execute(text("INSERT INTO users (id, email, name, avatar_url, created_at) VALUES (5, 'a@x', 'A', '', '2026-10-01'), (6, 'b@x', 'B', '', '2026-10-01')"))
        c.execute(text("INSERT INTO memberships (user_id, workspace_id, role, created_at) VALUES (6, 1, 'member', '2026-10-01'), (5, 1, 'owner', '2026-10-01')"))
        c.execute(text("INSERT INTO jira_issues (issue_key, jira_id, summary, description, status, status_category, priority, issue_type, assignee, "
                       "assignee_id, creator, labels, comments_json, changelog_json, extra_json, url, ingested_at, workspace_id) VALUES "
                       "('P-1', '', '', '', '', '', '', '', '', '', '', '', '[]', '[]', '{}', '', '2026-10-01', 1)"))
        c.execute(text("INSERT INTO prds (created_by_user_id, title, problem, service, issue_key, issue_keys, markdown, sources, snapshot_id, branch, "
                       "commit_sha, llm_used, created_at, workspace_id) VALUES (6, 't', '', '', '', '[]', '', '[]', 0, '', '', 0, '2026-10-01', 1)"))
        c.execute(text("INSERT INTO connections (provider, name, config, secrets, secret_hints, status, last_error, updated_by, created_at, updated_at, workspace_id) "
                       "VALUES ('jira', 'default', '{}', '', '{}', 'connected', '', '', '2026-10-01', '2026-10-01', 1), "
                       "('llm', 'default', '{}', '', '{}', 'connected', '', '', '2026-10-01', '2026-10-01', 1)"))
    command.upgrade(cfg, "0015")
    with engine.begin() as c:
        assert c.execute(text("SELECT owner_user_id FROM jira_issues")).scalar() == 5
        assert c.execute(text("SELECT owner_user_id FROM prds")).scalar() == 6  # its creator
        assert dict(c.execute(text("SELECT provider, user_id FROM connections")).fetchall()) == {"jira": 5, "llm": 0}
    command.downgrade(cfg, "0014")
    command.upgrade(cfg, "head")


def test_one_owner_per_workspace_keeps_the_earliest_owner(tmp_path):
    """0027: the earliest owner stays owner, later owners become admins (audited), pending owner invitations for a
    workspace with an owner become admin invitations; then the database refuses a second owner."""
    import pytest
    from sqlalchemy.exc import IntegrityError

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0026")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01'), "
                       "(2, 'empty', 'e', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        c.execute(text("INSERT INTO users (id, email, name, avatar_url, created_at) VALUES (5, 'a@x', 'A', '', '2026-10-01'), "
                       "(6, 'b@x', 'B', '', '2026-10-01'), (7, 'c@x', 'C', '', '2026-10-01')"))
        c.execute(text("INSERT INTO memberships (user_id, workspace_id, role, created_at) VALUES (6, 1, 'owner', '2026-10-05'), "
                       "(5, 1, 'owner', '2026-10-02'), (7, 1, 'member', '2026-10-01')"))
        c.execute(text("INSERT INTO auth_tokens (kind, token_hash, email, workspace_id, role, created_at, expires_at) VALUES "
                       "('invite', 'h1', 'd@x', 1, 'owner', '2026-10-01', '2099-01-01'), "
                       "('invite', 'h2', 'e@x', 2, 'owner', '2026-10-01', '2099-01-01')"))
    command.upgrade(cfg, "0027")
    with engine.begin() as c:
        assert dict(c.execute(text("SELECT user_id, role FROM memberships WHERE workspace_id = 1")).fetchall()) == {5: "owner", 6: "admin", 7: "member"}
        assert dict(c.execute(text("SELECT token_hash, role FROM auth_tokens")).fetchall()) == {"h1": "admin", "h2": "owner"}  # no owner yet in 2
        audit = c.execute(text("SELECT workspace_id, target, action FROM audit_events")).fetchall()
        assert [tuple(row) for row in audit] == [(1, "b@x", "member.role")]
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.execute(text("UPDATE memberships SET role = 'owner' WHERE user_id = 6"))
    command.downgrade(cfg, "0026")
    command.upgrade(cfg, "head")


def test_indexed_branches_become_code_index_rows(tmp_path):
    """0035: each repository's indexed branches and product branch become queued code_indexes rows (product
    branch kept fresh); old questions belong to the workspace's only repository."""
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0034")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01'), "
                       "(2, 'two', 't', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        for rid, ws, name, indexed, product in ((1, 1, "Product", '["main", "feature/x"]', "main"), (2, 2, "A", "[]", ""), (3, 2, "B", "[]", "develop")):
            c.execute(text("INSERT INTO repositories (id, workspace_id, name, provider, remote_url, mode, local_path, default_branch, product_branch, "
                           "release_pattern, merge_format, path_scopes, mainline_path_scopes, ui_path, tracked, last_fetch_status, last_fetch_error, "
                           "branches_cache, indexed_branches, created_at, updated_at) VALUES (:id, :ws, :name, 'github', '', 'managed', '', 'main', :p, "
                           "'', 'any', '[]', '[]', '', 0, 'never', '', '[]', :ix, '2026-10-01', '2026-10-01')"),
                      {"id": rid, "ws": ws, "name": name, "p": product, "ix": indexed})
        c.execute(text("INSERT INTO codebase_asks (id, workspace_id, question, answer, citations, snapshot_id, branch, commit_sha, llm_used, created_at) "
                       "VALUES (1, 1, 'q', 'a', '[]', 0, 'main', '', 0, '2026-10-01'), (2, 2, 'q', 'a', '[]', 0, 'main', '', 0, '2026-10-01')"))
    command.upgrade(cfg, "0035")
    with engine.begin() as c:
        rows = [tuple(r) for r in c.execute(text("SELECT repository_id, branch, keep_fresh, status FROM code_indexes ORDER BY repository_id, branch"))]
        assert rows == [(1, "feature/x", 0, "queued"), (1, "main", 1, "queued"), (2, "main", 1, "queued"), (3, "develop", 1, "queued")]
        asks = dict(c.execute(text("SELECT id, repository_id FROM codebase_asks")).fetchall())
        assert asks == {1: 1, 2: None}  # workspace 2 has two repositories: left unassigned
        assert c.execute(text("SELECT feedback FROM codebase_asks WHERE id = 1")).scalar() == ""
    command.downgrade(cfg, "0034")
    command.upgrade(cfg, "head")


def test_existing_workspaces_keep_the_models_they_used(tmp_path):
    """0037: models are workspace choices now; each workspace gets the values the code used to assume, and the Sales
    sync takes the Daily sync's schedule."""
    import json

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0036")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        rows = [("llm", {"providers": {"openai": {"protocol": "openai"}}, "routes": {"default": {"provider": "openai", "model": ""},
                                                                                 "docs": {"provider": "openai", "model": "x-docs"}}}),
                ("cartesia", {"voice_id": "v"}), ("elevenlabs", {}), ("heygen", {"default_engine": "avatar_v"})]
        for provider, config in rows:
            c.execute(text("INSERT INTO connections (provider, name, config, secrets, secret_hints, status, last_error, updated_by, created_at, "
                           "updated_at, workspace_id, user_id) VALUES (:p, 'default', :c, '', '{}', 'connected', '', '', '2026-10-01', '2026-10-01', 1, 0)"),
                      {"p": provider, "c": json.dumps(config)})
        c.execute(text("INSERT INTO pipeline_configs (workspace_id, pipeline_id, enabled, schedule, schedule_enabled, settings, next_fire_at, updated_at) "
                       "VALUES (1, 'daily-sync', 1, '30 7 * * *', 1, '{}', '2026-11-20 02:00:00', '2026-10-01')"))
    command.upgrade(cfg, "0037")
    with engine.begin() as c:
        configs = {p: json.loads(v) for p, v in c.execute(text("SELECT provider, config FROM connections")).fetchall()}
        assert configs["llm"]["routes"]["default"]["model"] == "gpt-4o-mini" and configs["llm"]["routes"]["docs"]["model"] == "x-docs"
        assert configs["cartesia"]["model"] == "sonic-3" and configs["cartesia"]["avatar_model"] == "sonic-3.6"
        assert configs["elevenlabs"]["model"] == "eleven_multilingual_v2"
        assert configs["heygen"]["default_engine"] == "avatar_v"                       # a choice already made stays
        sales = c.execute(text("SELECT enabled, schedule, schedule_enabled, next_fire_at FROM pipeline_configs WHERE pipeline_id = 'sales-sync'")).one()
        assert tuple(sales)[:3] == (1, "30 7 * * *", 1) and str(sales[3]).startswith("2026-11-20")
    command.downgrade(cfg, "0036")
    command.upgrade(cfg, "head")


def _json(value):
    """A JSON column as read back: a string on SQLite, already a dict on Postgres (JSONB)."""
    import json

    return value if isinstance(value, (dict, list)) else json.loads(value)


def test_brand_files_track_the_logos_a_workspace_uploaded(tmp_path):
    """0038: brand_files exists and logos already uploaded into a workspace's brand/ folder are tracked."""
    from app.storage import workspaces_root

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0037")
    wid = 9101
    logo = workspaces_root() / f"ws-{wid}" / "brand" / "logo-dark.png"
    logo.parent.mkdir(parents=True, exist_ok=True)
    logo.write_bytes(b"\x89PNG own")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (:id, :slug, 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"), {"id": wid, "slug": f"w{wid}"})
    command.upgrade(cfg, "0038")
    with engine.begin() as c:
        rows = c.execute(text("SELECT kind, path FROM brand_files WHERE workspace_id = :w"), {"w": wid}).fetchall()
    assert rows and all(kind for kind, _ in rows)
    command.downgrade(cfg, "0037")
    command.upgrade(cfg, "head")


def test_product_areas_become_rows_without_rewriting_launches(tmp_path):
    """0040: profile launch_areas become workspace_launch_areas rows (in order, with their source); each launch's area
    version moves to the new version of the same list, so nothing is rewritten; the profile keys go."""
    import hashlib
    import json

    from app.services.launch_text import FALLBACK, TEXT_VERSION, areas_version, industry_list

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0039")
    areas = [{"name": "Billing", "covers": "Plans, pricing, invoices and payments."},
             {"name": "Campaigns", "covers": "Creating and running outreach to contacts."}]
    industries = industry_list({"industries": "Retail"})
    old_version = hashlib.sha256(json.dumps({"areas": areas + [dict(FALLBACK)], "text": TEXT_VERSION, "industries": industries},
                                            sort_keys=True).encode()).hexdigest()[:16]
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9301, 'w9301', 'w', 'organization', 'UTC', :p, '', 1, '2026-10-01', '2026-10-01')"),
                  {"p": json.dumps({"launch_areas": areas, "launch_areas_source": "generated", "industries": "Retail"})})
        from app.models import MarketingFeature

        for fid, version in ((9401, old_version), (9402, "stale")):  # Core insert: the model's column defaults fill the rest
            c.execute(MarketingFeature.__table__.insert().values(id=fid, workspace_id=9301, name=f"f{fid}", identity=f"f{fid}",
                                                                  table_text_areas=version, table_text_source="agent"))
            c.execute(text("UPDATE marketing_features SET area = 'Billing' WHERE id = :id"), {"id": fid})  # the column of that time
    command.upgrade(cfg, "0040")
    with engine.begin() as c:
        rows = c.execute(text("SELECT id, name, source FROM workspace_launch_areas WHERE workspace_id = 9301 ORDER BY position")).fetchall()
        assert [(r[1], r[2]) for r in rows] == [("Billing", "generated"), ("Campaigns", "generated")]
        profile = _json(c.execute(text("SELECT profile FROM workspaces WHERE id = 9301")).scalar())
        assert "launch_areas" not in profile and "launch_areas_source" not in profile and profile["industries"] == "Retail"
        new = areas_version([{"id": r[0], "name": r[1], "covers": a["covers"]} for r, a in zip(rows, areas)] + [dict(FALLBACK)], industries)
        versions = dict(c.execute(text("SELECT id, table_text_areas FROM marketing_features WHERE id IN (9401, 9402)")).fetchall())
        assert versions == {9401: new, 9402: "stale"}
    command.downgrade(cfg, "0039")
    command.upgrade(cfg, "head")


def test_voices_become_the_workspaces_own_library(tmp_path):
    """0041: a narrator chosen in the Cartesia connection becomes the brand narrator; the narrator ID fields leave the
    connection; a workspace without one gets nothing."""
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0040")
    own, other = 9501, 9503
    with engine.begin() as c:
        for wid in (own, other):
            c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                           "VALUES (:id, :slug, 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"),
                      {"id": wid, "slug": f"w{wid}"})
        for wid, config in ((own, {"model": "m", "marketing_voice_id": "own-narrator", "voice_id": "older"}), (other, {"model": "m"})):
            from app.models import Connection

            c.execute(Connection.__table__.insert().values(workspace_id=wid, provider="cartesia", user_id=0, config=config))
    command.upgrade(cfg, "0041")
    with engine.begin() as c:
        rows = c.execute(text("SELECT workspace_id, voice_id, role FROM brand_voices ORDER BY workspace_id, position")).fetchall()
        assert [(r[1], r[2]) for r in rows if r[0] == own] == [("own-narrator", "narrator")]
        assert not [r for r in rows if r[0] == other]
        configs = {w: _json(cfg_) for w, cfg_ in c.execute(text("SELECT workspace_id, config FROM connections"))}
        assert configs[own] == {"model": "m"} and configs[other] == {"model": "m"}
    command.downgrade(cfg, "0040")
    command.upgrade(cfg, "head")


def test_avatar_voices_join_the_library(tmp_path):
    """0042: avatar voice IDs leave the connections and join Brand voices; the default one is the presenter."""
    import json

    from app.models import Connection

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0041")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9601, 'w9601', 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        for provider, config in (("elevenlabs", {"model": "m", "voice_id": "el-1", "voice_name": "Ella"}),
                                 ("heygen", {"default_engine": "e", "voice_id": "hg-1", "voice_name": "Hal"})):
            c.execute(Connection.__table__.insert().values(workspace_id=9601, provider=provider, user_id=0, config=config))
    command.upgrade(cfg, "0042")
    with engine.begin() as c:
        rows = c.execute(text("SELECT provider, voice_id, name, role FROM brand_voices WHERE workspace_id = 9601 ORDER BY position")).fetchall()
        assert [tuple(r) for r in rows] == [("elevenlabs", "el-1", "Ella", "presenter"), ("heygen", "hg-1", "Hal", "")]
        configs = {p: _json(v) for p, v in c.execute(text("SELECT provider, config FROM connections WHERE workspace_id = 9601"))}
        assert configs == {"elevenlabs": {"model": "m"}, "heygen": {"default_engine": "e"}}
    command.upgrade(cfg, "head")


def test_market_watch_settings_move_into_workspace_columns(tmp_path):
    """0043: the profile key market_watch becomes the workspace's market_* columns and leaves the profile."""
    import json

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0042")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9701, 'w9701', 'w', 'organization', 'UTC', :p, '', 1, '2026-10-01', '2026-10-01')"),
                  {"p": json.dumps({"market_watch": {"ambiguous_names": ["Bland "], "news_terms": ["voice"], "news_region": "in"}, "product_name": "X"})})
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9702, 'w9702', 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"))
    command.upgrade(cfg, "0043")
    with engine.begin() as c:
        rows = {r[0]: r[1:] for r in c.execute(text(
            "SELECT id, market_ambiguous_names, market_news_terms, market_news_region, profile FROM workspaces WHERE id IN (9701, 9702)"))}
        names, terms, region, profile = rows[9701]
        assert (_json(names), _json(terms), region) == (["bland"], ["voice"], "IN") and _json(profile) == {"product_name": "X"}
        assert (_json(rows[9702][0]), _json(rows[9702][1]), rows[9702][2]) == ([], [], "")
    command.downgrade(cfg, "0042")
    command.upgrade(cfg, "head")


def test_launches_point_at_their_area_by_id(tmp_path):
    """0044: area_id is filled from the area name each launch stored; Miscellaneous keeps none; the text column goes."""
    from app.models import MarketingFeature

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0043")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9801, 'w9801', 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        area = c.execute(text("INSERT INTO workspace_launch_areas (workspace_id, name, covers, position, source, updated_at) "
                              "VALUES (9801, 'Billing', 'Plans and invoices.', 1, 'person', '2026-10-01') RETURNING id")).scalar()
        for fid, name in ((9901, "Billing"), (9902, "Miscellaneous")):
            c.execute(MarketingFeature.__table__.insert().values(id=fid, workspace_id=9801, name=f"f{fid}", identity=f"f{fid}", table_text_source="agent"))
            c.execute(text("UPDATE marketing_features SET area = :a WHERE id = :id"), {"a": name, "id": fid})
    command.upgrade(cfg, "0044")
    with engine.begin() as c:
        ids = dict(c.execute(text("SELECT id, area_id FROM marketing_features WHERE id IN (9901, 9902)")).fetchall())
        assert ids == {9901: area, 9902: None}
        assert "area" not in {col["name"] for col in sa.inspect(c).get_columns("marketing_features")}
    command.downgrade(cfg, "0043")
    with engine.begin() as c:
        assert dict(c.execute(text("SELECT id, area FROM marketing_features WHERE id IN (9901, 9902)")).fetchall()) == {9901: "Billing", 9902: "Miscellaneous"}
    command.upgrade(cfg, "head")


def test_a_scheduled_daily_sync_becomes_component_schedules(tmp_path):
    """0049: a workspace whose Daily sync was scheduled keeps the same start on each sync component (spaced as the
    Daily sync ran them); a component with its own schedule keeps it; "Sync everything" loses its schedule."""
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("m0049", Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0049_sync_components.py")
    m0049 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m0049)
    assert m0049.shifted("0 8 * * *", 30) == "30 8 * * *" and m0049.shifted("50 23 * * *", 15) == "50 23 * * *"
    assert m0049.shifted("*/30 * * * *", 15) == "*/30 * * * *"

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0048")
    with engine.begin() as c:
        for wid in (9201, 9202):
            c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                           "VALUES (:id, :slug, 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"),
                      {"id": wid, "slug": f"w{wid}"})
        rows = [(9201, "daily-sync", "0 7 * * 1-5", True), (9201, "release-notes", "0 10 * * *", True),
                (9202, "daily-sync", "0 8 * * *", False)]
        for wid, pid, schedule, on in rows:
            c.execute(text("INSERT INTO pipeline_configs (workspace_id, pipeline_id, enabled, schedule, schedule_enabled, settings, updated_at) "
                           "VALUES (:ws, :p, :t, :s, :on, '{}', '2026-10-01')"), {"ws": wid, "p": pid, "t": True, "s": schedule, "on": on})
    command.upgrade(cfg, "0049")
    with engine.begin() as c:
        got = {(r[0], r[1]): (r[2], bool(r[3])) for r in c.execute(text(
            "SELECT workspace_id, pipeline_id, schedule, schedule_enabled FROM pipeline_configs WHERE workspace_id IN (9201, 9202)"))}
    assert got[(9201, "codebase")] == ("0 7 * * 1-5", True) and got[(9201, "market-watch")] == ("0 7 * * 1-5", True)
    assert got[(9201, "feature-discovery")] == ("30 7 * * 1-5", True) and got[(9201, "sheet-sync")] == ("45 7 * * 1-5", True)
    assert got[(9201, "release-notes")] == ("0 10 * * *", True)        # its own schedule is kept
    assert got[(9201, "daily-sync")] == ("0 7 * * 1-5", False)
    assert (9202, "codebase") not in got and got[(9202, "daily-sync")] == ("0 8 * * *", False)   # was not scheduled
    command.downgrade(cfg, "0048")
    command.upgrade(cfg, "head")


def test_a_saved_design_system_becomes_version_one(tmp_path):
    """0050: design system versions; a workspace that saved a design system gets it as version 1."""
    import json

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0049")
    saved = {"collateral_design": {"system": {"name": "Acme"}, "source": "ai", "file_name": "acme.pdf", "updated_by": "a@acme.test"}}
    with engine.begin() as c:
        for wid, profile in ((9301, saved), (9302, {})):
            c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                           "VALUES (:id, :slug, 'w', 'organization', 'UTC', :p, '', 1, '2026-10-01', '2026-10-01')"),
                      {"id": wid, "slug": f"w{wid}", "p": json.dumps(profile)})
    command.upgrade(cfg, "0050")
    with engine.begin() as c:
        rows = c.execute(text("SELECT workspace_id, version, source, file_name, created_by FROM design_system_versions WHERE workspace_id IN (9301, 9302)")).fetchall()
        profiles = {r[0]: _json(r[1]) for r in c.execute(text("SELECT id, profile FROM workspaces WHERE id IN (9301, 9302)"))}
    assert [tuple(r) for r in rows] == [(9301, 1, "ai", "acme.pdf", "a@acme.test")]
    assert profiles[9301]["collateral_design"]["version"] == 1 and "collateral_design" not in profiles[9302]
    command.downgrade(cfg, "0049")
    command.upgrade(cfg, "head")


def test_runs_keep_their_diagnostics_column(tmp_path):
    """0051: `runs.diagnostics` (the raw errors behind a failure, for the team's alert) starts empty for old runs."""
    from sqlalchemy import inspect

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0050")
    assert "diagnostics" not in {col["name"] for col in inspect(engine).get_columns("runs")}
    command.upgrade(cfg, "0051")
    column = {col["name"]: col for col in inspect(engine).get_columns("runs")}["diagnostics"]
    assert column["nullable"] is False and "[]" in str(column["default"])
    command.downgrade(cfg, "0050")
    assert "diagnostics" not in {col["name"] for col in inspect(engine).get_columns("runs")}
    command.upgrade(cfg, "head")


def test_discovered_features_get_their_release_date_from_the_release_history(tmp_path):
    """0052: `marketing_features.released_at` is filled from the merge time of each feature's evidence commit."""
    import json

    from sqlalchemy import inspect

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0051")

    def insert(c, table, values):
        columns = inspect(engine).get_columns(table)
        is_json = {col["name"] for col in columns if "JSON" in str(col["type"]).upper()}
        row = {col["name"]: (0 if "INT" in str(col["type"]).upper() else "{}" if col["name"] in is_json
                             else "2026-10-01" if col["name"].endswith("_at") else "")
               for col in columns if not col["nullable"] and col["default"] is None} | values
        cast = engine.dialect.name == "postgresql"
        marks = ", ".join(f"CAST(:{k} AS jsonb)" if cast and k in is_json else f":{k}" for k in row)
        c.execute(text(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})"), row)

    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9401, 'w9401', 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        insert(c, "release_jobs", {"id": 9401, "workspace_id": 9401, "branch": "release/2026-11-19", "sha": "head", "merged_at": "2026-11-19T10:00:00+05:30",
                                   "commits": json.dumps([{"sha": "abc", "merged_at": "2026-11-18T09:30:00+00:00"}])})
        for fid, sha, source in ((9401, "abc", "codebase"), (9402, "head", "codebase"), (9403, "zzz", "codebase"), (9404, "abc", "sheet")):
            insert(c, "marketing_features", {"id": fid, "workspace_id": 9401, "name": f"f{fid}", "identity": f"f{fid}", "source": source,
                                             "evidence": json.dumps([{"sha": sha, "quote": "q"}]), "decision": "{}", "revision": 1})
    command.upgrade(cfg, "0052")
    with engine.begin() as c:
        got = {r[0]: r[1] for r in c.execute(text("SELECT id, released_at FROM marketing_features WHERE workspace_id = 9401"))}
    assert str(got[9401]).startswith("2026-11-18 09:30") and str(got[9402]).startswith("2026-11-19 04:30")
    assert got[9403] is None and got[9404] is None
    command.downgrade(cfg, "0051")
    command.upgrade(cfg, "head")


def test_launch_films_leave_campaigns_files_and_video_cells(tmp_path):
    """0053: every launch film is removed (records, storage rows, server files, the app's Video cell); other content stays."""
    import json

    from sqlalchemy import inspect

    from app.storage import workspaces_root

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0052")

    def insert(c, table, values):
        columns = inspect(engine).get_columns(table)
        is_json = {col["name"] for col in columns if "JSON" in str(col["type"]).upper()}
        row = {col["name"]: (0 if "INT" in str(col["type"]).upper() else "{}" if col["name"] in is_json
                             else "2026-10-01" if col["name"].endswith("_at") else "")
               for col in columns if not col["nullable"] and col["default"] is None} | values
        cast = engine.dialect.name == "postgresql"
        marks = ", ".join(f"CAST(:{k} AS jsonb)" if cast and k in is_json else f":{k}" for k in row)
        c.execute(text(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})"), row)

    def asset(name, channel, file_id=""):
        return {"filename": name, "channel": channel, "mime": "x", **({"file_id": file_id, "drive_url": "u"} if file_id else {})}

    film = "https://drive.google.com/file/d/abc/view"
    marketing = workspaces_root() / "ws-9501" / "marketing"
    for cid in (9501, 9502, 9503):
        (marketing / str(cid) / "drafts" / "film-trace").mkdir(parents=True, exist_ok=True)
    for name in ("youtube_short-portrait.mp4", "youtube_short.json", "drafts/youtube_short.json", "drafts/article.json",
                 "article.html", "article.json", "pmm-decision.json"):
        (marketing / "9501" / name).write_text("x")
    (marketing / "9501" / "youtube_short" / "versions" / "v1").mkdir(parents=True)
    (marketing / "9501" / "youtube_short" / "versions" / "v1" / "cut.mp4").write_text("x")
    (marketing / "9502" / "youtube_landscape_video-landscape.mp4").write_text("x")
    (marketing / "9503" / "linkedin_post.md").write_text("x")
    legacy = workspaces_root() / "w9501" / "marketing" / "9502"  # a folder still named by the workspace's slug
    legacy.mkdir(parents=True)
    (legacy / "youtube_landscape_video-landscape.mp4").write_text("x")

    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9501, 'w9501', 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        features = {9501: (f"YouTube Short: {film}", "In Progress"), 9502: (f"YouTube landscape video: {film}", "In Progress"),
                    9503: ("Our own cut, see the team folder", "Completed"),
                    9504: (f"LinkedIn portrait video: {film}\nTeam notes: https://drive.google.com/file/d/xyz/view", "Completed")}
        for fid, (video, sheet_status) in features.items():
            insert(c, "marketing_features", {"id": fid, "workspace_id": 9501, "name": f"f{fid}", "identity": f"f{fid}", "evidence": "[]",
                                             "decision": "{}", "revision": 1, "video": video, "sheet_status": sheet_status,
                                             "tag": "In pipeline", "stage": "review"})
        # 9501: a carousel... plus a Short awaiting review (mixed). 9502: films only. 9503: no film (untouched).
        insert(c, "marketing_campaigns", {"id": 9501, "workspace_id": 9501, "feature_id": 9501, "feature_revision": 1, "status": "review",
                                          "error": "", "content": json.dumps({
                                              "requested_formats": ["article", "youtube_short"],
                                              "formats": {"article": {"status": "completed"}, "youtube_short": {"status": "completed"}},
                                              "decision": {"assignments": [{"format": "article"}, {"format": "youtube_short"}]},
                                              "log": [{"step": "article", "stage": "generating"}, {"step": "youtube_short", "stage": "rendering"}]}),
                                          "assets": json.dumps([asset("article.html", "article", "d1"), asset("youtube_short-portrait.mp4", "youtube_short", "d2"),
                                                                asset("youtube_short.json", "youtube_short")])})
        insert(c, "marketing_campaigns", {"id": 9502, "workspace_id": 9501, "feature_id": 9502, "feature_revision": 1, "status": "partial",
                                          "error": "Needs retry: youtube_landscape_video", "content": json.dumps({
                                              "requested_formats": ["youtube_landscape_video"],
                                              "formats": {"youtube_landscape_video": {"status": "failed"}}}),
                                          "assets": json.dumps([asset("youtube_landscape_video-landscape.mp4", "youtube_landscape_video", "d3")])})
        insert(c, "marketing_campaigns", {"id": 9503, "workspace_id": 9501, "feature_id": 9503, "feature_revision": 1, "status": "completed",
                                          "error": "", "content": json.dumps({"requested_formats": ["linkedin_post"],
                                                                              "formats": {"linkedin_post": {"status": "completed"}}}),
                                          "assets": json.dumps([asset("linkedin_post.md", "linkedin_post")])})
        insert(c, "marketing_campaigns", {"id": 9504, "workspace_id": 9501, "feature_id": 9504, "feature_revision": 1, "status": "partial",
                                          "error": "Needs retry: YouTube Short (x), LinkedIn post (y)", "content": json.dumps({
                                              "requested_formats": ["linkedin_post", "youtube_short"],
                                              "formats": {"linkedin_post": {"status": "failed", "error": "The AI timed out."},
                                                          "youtube_short": {"status": "failed", "error": "x"}}}),
                                          "assets": "[]"})
        insert(c, "marketing_campaigns", {"id": 9505, "workspace_id": 9501, "feature_id": 9504, "feature_revision": 1, "status": "completed",
                                          "error": "", "content": json.dumps({"requested_formats": ["linkedin_post"],
                                                                              "formats": {"linkedin_post": {"status": "completed"}},
                                                                              "log": [{"step": "youtube_short", "stage": "failed"}]}),
                                          "assets": "[]"})
        for sid, ref, name in ((9501, "9501", "article.html"), (9502, "9501", "youtube_short-portrait.mp4"),
                               (9503, "9502", "youtube_landscape_video-landscape.mp4")):
            insert(c, "stored_files", {"id": sid, "workspace_id": 9501, "owner_type": "campaign", "owner_ref": ref, "name": name})

    command.upgrade(cfg, "0053")
    command.upgrade(cfg, "0053")  # a second run changes nothing
    with engine.begin() as c:
        campaigns = {r[0]: (r[1], r[2], _json(r[3]), _json(r[4])) for r in c.execute(text(
            "SELECT id, status, error, content, assets FROM marketing_campaigns WHERE workspace_id = 9501"))}
        stored = sorted(r[0] for r in c.execute(text("SELECT name FROM stored_files WHERE workspace_id = 9501")))
        feats = {r[0]: r[1:] for r in c.execute(text("SELECT id, video, sheet_status, tag, stage FROM marketing_features WHERE workspace_id = 9501"))}

    assert 9502 not in campaigns  # films only: the campaign goes
    status, error, content, assets = campaigns[9501]
    assert (status, error) == ("completed", "")
    assert content["requested_formats"] == ["article"] and list(content["formats"]) == ["article"]
    assert content["decision"]["assignments"] == [{"format": "article"}]
    assert content["log"] == [{"step": "article", "stage": "generating"}]
    assert [a["filename"] for a in assets] == ["article.html"]
    assert campaigns[9503][0] == "completed" and campaigns[9503][3][0]["filename"] == "linkedin_post.md"
    assert stored == ["article.html"]
    assert campaigns[9505][0] == "completed" and campaigns[9505][2]["log"] == []  # a film left only in the log
    assert campaigns[9504][:2] == ("partial", "Needs retry: LinkedIn post (The AI timed out.)")

    left = sorted(str(p.relative_to(marketing)) for p in marketing.rglob("*"))
    assert left == ["9501", "9501/article.html", "9501/article.json", "9501/drafts", "9501/drafts/article.json",
                    "9501/pmm-decision.json", "9503", "9503/drafts", "9503/drafts/film-trace", "9503/linkedin_post.md"]

    assert feats[9501] == ("", "Completed", "Done", "")
    assert feats[9502][0] == "" and feats[9502][1] == "In Progress"  # no finished campaign left: status stays
    assert feats[9503] == ("Our own cut, see the team folder", "Completed", "In pipeline", "review")  # untouched
    # A film link on a feature without a film campaign goes too; a person's own line stays.
    assert feats[9504] == ("Team notes: https://drive.google.com/file/d/xyz/view", "Completed", "In pipeline", "")
    assert not legacy.exists()
    command.downgrade(cfg, "0052")
    command.upgrade(cfg, "head")


def test_sales_interactions_become_accepted_sources(tmp_path):
    """0054: every logged interaction becomes an accepted source of its deal; people's notes get "note:<id>" on both."""
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0053")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'W', 'team', 'UTC', '{}', 'k', 0, '2026-11-01', '2026-11-01')"))
        c.execute(text("INSERT INTO sales_deals (id, workspace_id, name, company, account_key, use_case, stage, owner_name, owner_email, "
                       "milestone, notes, paused, archived, hubspot, created_at, updated_at) VALUES "
                       "(1, 1, 'Acme', 'Acme', 'acme', '', 'Discovery', '', '', '', '', false, false, '{}', '2026-11-01', '2026-11-01')"))
        c.execute(text("INSERT INTO sales_interactions (id, workspace_id, deal_id, kind, occurred_at, text, external_id, created_at) VALUES "
                       "(7, 1, 1, 'call', '2026-11-02 10:00:00', 'Asked for pricing', '', '2026-11-02'), "
                       "(8, 1, 1, 'meeting', '2026-11-03 11:00:00', 'Pilot review', 'fireflies:abc', '2026-11-03'), "
                       "(9, 1, 1, 'meeting', '2026-11-04 12:00:00', 'Demo', 'gcal:ev1', '2026-11-04'), "
                       "(10, 1, 1, 'meeting', '2026-11-04 12:00:00', 'Demo again', 'gcal:ev1', '2026-11-04')"))  # logged twice
    command.upgrade(cfg, "0054")
    with engine.begin() as c:
        rows = c.execute(text("SELECT external_id, provider, kind, status, match_reason, text FROM sales_sources ORDER BY external_id")).all()
        assert [tuple(r) for r in rows] == [
            ("fireflies:abc", "fireflies", "meeting", "accepted", "logged_before", "Pilot review"),
            ("gcal:ev1", "calendar", "meeting", "accepted", "logged_before", "Demo"),
            ("note:7", "note", "note", "accepted", "added", "Asked for pricing"),
        ]
        assert c.execute(text("SELECT external_id FROM sales_interactions WHERE id = 7")).scalar() == "note:7"
    command.downgrade(cfg, "0053")
    with engine.begin() as c:
        assert c.execute(text("SELECT external_id FROM sales_interactions WHERE id = 7")).scalar() == ""
    command.upgrade(cfg, "head")


def test_sales_understanding_tables_come_and_go(tmp_path):
    """0055: the deal understanding tables (new, empty) and a clean downgrade."""
    from sqlalchemy import inspect

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0055")
    tables = set(inspect(engine).get_table_names())
    assert {"sales_assessments", "sales_people", "sales_beliefs", "sales_facts", "sales_digests", "sales_issues"} <= tables
    command.downgrade(cfg, "0054")
    assert "sales_assessments" not in set(inspect(create_engine(url)).get_table_names())
    command.upgrade(cfg, "head")


def test_sales_outreach_columns_and_existing_tasks(tmp_path):
    """0056: outreach tables and columns; an existing email task becomes an external touch, an internal one stays."""
    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0055")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'W', 'team', 'UTC', '{}', 'k', 0, '2026-11-01', '2026-11-01')"))
        c.execute(text("INSERT INTO sales_deals (id, workspace_id, name, company, account_key, use_case, stage, owner_name, owner_email, "
                       "milestone, notes, paused, archived, hubspot, created_at, updated_at) VALUES "
                       "(1, 1, 'Acme', 'Acme', 'acme', '', 'Discovery', '', '', '', '', false, false, '{}', '2026-11-01', '2026-11-01')"))
        c.execute(text("INSERT INTO sales_tasks (id, workspace_id, deal_id, title, channel, due_date, owner_name, status, body, note, created_at, updated_at) "
                       "VALUES (1, 1, 1, 'Email Priya', 'email', '', '', 'open', '', '', '2026-11-01', '2026-11-01'), "
                       "(2, 1, 1, 'Prep deck', 'internal', '', '', 'open', '', '', '2026-11-01', '2026-11-01')"))
    command.upgrade(cfg, "0056")
    with engine.begin() as c:
        kinds = dict(c.execute(text("SELECT id, kind FROM sales_tasks")).all())
        assert kinds == {1: "external", 2: "internal"}
        assert c.execute(text("SELECT revision, nurture_stopped FROM sales_deals")).one() in ((0, 0), (0, False))
    command.downgrade(cfg, "0055")
    command.upgrade(cfg, "head")


def test_sales_library_tables_come_and_go(tmp_path):
    """0057: product knowledge and content library tables (new, empty); a clean downgrade."""
    from sqlalchemy import inspect

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0057")
    assert {"sales_knowledge_roots", "sales_knowledge_files", "sales_knowledge_chunks", "sales_folders", "sales_assets"} <= set(inspect(engine).get_table_names())
    command.downgrade(cfg, "0056")
    assert "sales_assets" not in set(inspect(create_engine(url)).get_table_names())
    command.upgrade(cfg, "head")


def test_sales_checks_improve_and_reminders_come_and_go(tmp_path):
    """0058: interaction checks, Improve items, reminders (new, empty) and the reminder settings column."""
    from sqlalchemy import inspect

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0058")
    assert {"sales_checks", "sales_improve_items", "sales_reminders"} <= set(inspect(engine).get_table_names())
    assert "reminders" in {c["name"] for c in inspect(engine).get_columns("sales_config")}
    command.downgrade(cfg, "0057")
    assert "sales_reminders" not in set(inspect(create_engine(url)).get_table_names())
    command.upgrade(cfg, "head")


def test_sales_handover_columns_start_without_consent(tmp_path):
    """0059: contact department, mobile, WhatsApp consent (off for every existing number), edited fields, left-the-CRM;
    consent on people; who changed a deal or contact; who set a belief; the trail index."""
    from sqlalchemy import inspect

    url, cfg, engine = _db(tmp_path)
    command.upgrade(cfg, "0058")
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (9701, 'w9701', 'w', 'organization', 'UTC', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        c.execute(text("INSERT INTO sales_deals (id, workspace_id, name, company, account_key, use_case, stage, owner_name, owner_email, "
                       "milestone, notes, paused, archived, hubspot, revision, nurture_stopped, review_date, next_batch_requested, "
                       "plan_settings, created_at, updated_at) VALUES (9701, 9701, 'd', 'c', 'c', 'u', 's', '', '', '', '', :f, :f, '{}', 0, "
                       ":f, '', :f, '{}', '2026-10-01', '2026-10-01')"), {"f": False})
        c.execute(text("INSERT INTO sales_contacts (id, workspace_id, deal_id, name, email, phone, role, linkedin, hubspot_contact_id, created_at) "
                       "VALUES (9701, 9701, 9701, 'Priya', '', '+15550001', '', '', '', '2026-10-01')"))
    command.upgrade(cfg, "0059")
    with engine.begin() as c:
        consent, edited, removed = c.execute(text("SELECT whatsapp_consent, edited_fields, removed_from_crm FROM sales_contacts WHERE id = 9701")).one()
    assert not consent and not removed and _json(edited) == []
    assert {"set_by", "reason"} <= {col["name"] for col in inspect(engine).get_columns("sales_beliefs")}
    command.downgrade(cfg, "0058")
    assert "whatsapp_consent" not in {col["name"] for col in inspect(create_engine(url)).get_columns("sales_contacts")}
    command.upgrade(cfg, "head")

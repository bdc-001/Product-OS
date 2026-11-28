"""AI, voice and avatar models are each workspace's own choice (bring your own key): nothing defaults in code.

Without AI models set up, every pipeline that uses AI is blocked (Run now, the scheduler, and pages that queue AI
work answer 409 "ai_not_configured" with a plain message); the Sales sync (HubSpot, Fireflies, Google Calendar)
keeps working. Model choices come from each provider's own list, and Test connection checks them.
"""

import json
import re
import types
from pathlib import Path

import pytest

from app.clients.llm import AiNotConfigured, LLMClient, chat_json, model_for
from app.connections import model_lists, registry
from app.services import workspace
from tests.conftest import TEST_LLM
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

APP = Path(__file__).resolve().parents[1] / "app"


# Without AI models

def test_no_ai_connection_means_no_model_and_a_clear_refusal(workspace_context):
    workspace_context.llm = {}
    assert model_for("release_notes") == "" and not LLMClient(surface="briefing").configured
    with pytest.raises(AiNotConfigured, match="Settings → Connections → AI models"):
        chat_json("briefing", "system", {"x": 1})


def test_ai_status_names_the_missing_piece(workspace_context):
    workspace_context.llm = {**TEST_LLM, "routes": {**TEST_LLM["routes"], "default": {"provider": "openai", "model": ""}}}
    assert workspace.ai_status() == (False, "Choose a model for the Default group in Settings → Connections → AI models.")
    workspace_context.llm = {**TEST_LLM, "provider_keys": {"anthropic": "k"}}
    ready, why = workspace.ai_status()
    assert not ready and "API key for OpenAI" in why
    workspace_context.llm = dict(TEST_LLM)
    assert workspace.ai_status() == (True, "")


def test_groups_without_a_model_use_the_default_groups_model(ai_ready):
    assert model_for("copilot") == model_for("prototype") == model_for("briefing") == "test-default-model"
    assert model_for("release_notes") == "claude-test-docs" and model_for("marketing_manager") == "claude-test-marketing"
    resolved = workspace.resolve_llm("release_notes")
    assert resolved["protocol"] == "anthropic" and resolved["api_key"] == "sk-ant-test"


def test_without_ai_the_ai_pipelines_are_blocked_and_sales_keeps_running(native, client):
    owner = signed_in(role="owner")
    headers = _headers(owner)
    pipelines = {p["id"]: p for p in client.get("/api/pipelines", headers=headers).json()["pipelines"]}
    for pid in ("daily-sync", "release-notes", "codebase", "market-watch", "feature-discovery", "campaigns"):
        assert pipelines[pid]["readiness"]["status"] == "needs_connection" and "llm" in pipelines[pid]["readiness"]["missing"], pid
    assert pipelines["sales-sync"]["readiness"]["status"] == "ready"

    refused = client.post("/api/pipelines/daily-sync/run", headers=headers, json={})
    assert refused.status_code == 409 and "AI models are not set up" in refused.json()["detail"]["message"]
    direct = client.post("/api/refresh", headers=headers)            # a page that queues AI work directly
    assert direct.status_code == 409 and direct.json()["code"] == "ai_not_configured"
    assert client.post("/api/pipelines/sales-sync/run", headers=headers, json={}).status_code == 202

    # Saving an AI connection with a Default model and its key makes them ready (no test call to the provider here).
    saved = client.put("/api/connections/llm", headers=headers, json={"values": TEST_LLM, "test": False})
    assert saved.status_code == 200
    pipelines = {p["id"]: p for p in client.get("/api/pipelines", headers=headers).json()["pipelines"]}
    assert pipelines["daily-sync"]["readiness"]["status"] == "ready"


AI_PAGE_ACTIONS = [
    ("/api/roadmap/generate", {}), ("/api/prd/generate", {}), ("/api/copilot/plan", {}), ("/api/notes/assist", {}),
    ("/api/comms/generate", {}), ("/api/codebase/ask", {}), ("/api/codebase/live", {}), ("/api/pipeline/run", {}),
    ("/api/competitors/signals/1/ticket", {}), ("/api/avatar-videos/script", {}), ("/api/codebase/questions", {}),
]


@pytest.mark.parametrize("path, body", AI_PAGE_ACTIONS)
def test_page_actions_that_call_ai_refuse_instead_of_a_quiet_fallback(native, client, path, body):
    """Without AI models, a page action that calls AI answers 409 ai_not_configured (never a non-AI stand-in)."""
    owner = signed_in(role="owner")
    response = client.post(path, headers=_headers(owner), json=body)
    assert response.status_code == 409 and response.json().get("code") == "ai_not_configured", (path, response.status_code, response.text[:200])


def test_design_system_import_refuses_without_ai(native, client):
    owner = signed_in(role="owner")
    response = client.post("/api/design-system/import", headers=_headers(owner), files={"file": ("guide.pdf", b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 409 and response.json()["code"] == "ai_not_configured"


def test_the_daily_sync_no_longer_runs_the_sales_steps():
    from app.pipelines.registry import BY_ID

    assert not {"hubspot", "fireflies", "calendar"} & set(BY_ID["daily-sync"].steps)
    assert BY_ID["sales-sync"].steps == ("hubspot", "fireflies", "calendar") and BY_ID["sales-sync"].requires == ()
    assert "llm" in BY_ID["daily-sync"].requires and "llm" in BY_ID["avatar-videos"].requires


# Model lists, loaded live

class _Response:
    def __init__(self, status: int, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def test_model_lists_come_from_each_provider(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs.get("params")))
        if "anthropic" in url:
            page = (kwargs.get("params") or {}).get("after_id")
            if not page:
                return _Response(200, {"data": [{"id": "claude-b", "display_name": "Claude B"}], "has_more": True, "last_id": "claude-b"})
            return _Response(200, {"data": [{"id": "claude-a", "display_name": "Claude A"}], "has_more": False})
        if "cartesia" in url:
            return _Response(200, {"data": [{"id": "sonic-x", "capability": "tts"}, {"id": "ink-1", "capability": "stt"}]})
        if "elevenlabs" in url:
            return _Response(200, [{"model_id": "eleven_x", "name": "X", "can_do_text_to_speech": True},
                                   {"model_id": "eleven_sts", "can_do_text_to_speech": False}])
        if "heygen" in url:
            return _Response(200, {"data": [{"supported_api_engines": ["avatar_v", "avatar_iv"]}, {"supported_api_engines": ["avatar_iv"]}]})
        return _Response(200, {"data": [{"id": "model-b"}, {"id": "model-a"}, {"id": "model-a"}]})

    monkeypatch.setattr(model_lists, "get", fake_get)
    assert [m["id"] for m in model_lists.text_models("openai", "https://api.openai.com/v1", "k")] == ["model-a", "model-b"]
    assert [m["id"] for m in model_lists.text_models("anthropic", "https://api.anthropic.com/v1", "k")] == ["claude-a", "claude-b"]
    assert [m["id"] for m in model_lists.cartesia_models("k")] == ["sonic-x"]                 # text-to-speech only
    assert [m["id"] for m in model_lists.elevenlabs_models("k")] == ["eleven_x"]
    assert [m["id"] for m in model_lists.heygen_engines("k", "https://api.heygen.com")] == ["avatar_iv", "avatar_v"]
    with pytest.raises(model_lists.ModelListError, match="API key"):
        model_lists.cartesia_models("")


def test_test_connection_checks_every_chosen_model(monkeypatch):
    monkeypatch.setattr(registry, "get", lambda url, **kw: _Response(200, {"data": []}))
    monkeypatch.setattr(model_lists, "get", lambda url, **kw: _Response(200, {"data": [{"id": "test-default-model"}, {"id": "claude-test-docs"}]}))
    values = {**TEST_LLM, "routes": {**TEST_LLM["routes"], "marketing": {"provider": "anthropic", "model": "claude-typo"}}}
    result = registry._test_llm(values)
    assert not result.ok and "Marketing" in result.message and "claude-typo" in result.message
    no_default = registry._test_llm({**TEST_LLM, "routes": {"default": {"provider": "openai", "model": ""}}})
    assert not no_default.ok and "Default group" in no_default.message
    good = registry._test_llm({**TEST_LLM, "routes": {"default": {"provider": "openai", "model": "test-default-model"},
                                                      "docs": {"provider": "anthropic", "model": "claude-test-docs"}}})
    assert good.ok


def test_voice_tests_need_a_chosen_model(monkeypatch):
    monkeypatch.setattr(registry, "get", lambda url, **kw: _Response(200, {"tier": "creator", "data": {}}))
    monkeypatch.setattr(model_lists, "get", lambda url, **kw: _Response(200, {"data": [{"id": "sonic-x", "capability": "tts"}]}))
    assert "choose a Model" in registry._test_cartesia({"api_key": "k"}).message
    assert registry._test_cartesia({"api_key": "k", "model": "sonic-x"}).ok
    assert not registry._test_cartesia({"api_key": "k", "model": "sonic-x", "avatar_model": "sonic-old"}).ok


def test_elevenlabs_test_needs_no_user_read_permission(monkeypatch):
    """Keys limited to speech, voices and models pass; /v1/user/subscription (user_read) is never called."""
    from app.failures import is_raw

    urls = []
    monkeypatch.setattr(registry, "get", lambda url, **kw: urls.append(url) or _Response(200, {"voices": []}))
    monkeypatch.setattr(model_lists, "get", lambda url, **kw: _Response(200, [{"model_id": "eleven_x"}]))
    assert registry._test_elevenlabs({"api_key": "k", "model": "eleven_x"}).ok
    assert "choose a Model" in registry._test_elevenlabs({"api_key": "k"}).message
    assert not any("subscription" in url for url in urls)

    limited = {"detail": {"status": "missing_permissions", "message": "The API key you used is missing the permission voices_read to execute this operation."}}
    monkeypatch.setattr(registry, "get", lambda url, **kw: _Response(401, limited))
    result = registry._test_elevenlabs({"api_key": "k", "model": "eleven_x"})
    assert not result.ok and "voices_read" in result.message and "limited" in result.message
    assert not is_raw(result.message)          # shown as written, not replaced by the platform apology
    monkeypatch.setattr(registry, "get", lambda url, **kw: _Response(401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}}))
    bad = registry._test_elevenlabs({"api_key": "k", "model": "eleven_x"})
    assert not bad.ok and "refused the API key" in bad.message and not is_raw(bad.message)


def test_only_admins_load_model_lists(native, client, monkeypatch):
    slug = f"models-{__import__('uuid').uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    monkeypatch.setattr(model_lists, "get", lambda url, **kw: _Response(200, {"data": [{"id": "sonic-x", "capability": "tts"}]}))
    assert client.post("/api/connections/cartesia/models", headers=_headers(member), json={"values": {"api_key": "k"}}).status_code == 403
    listed = client.post("/api/connections/cartesia/models", headers=_headers(owner), json={"values": {"api_key": "k"}})
    assert listed.status_code == 200 and listed.json()["models"] == [{"id": "sonic-x", "label": "sonic-x"}]
    # AI models: only a saved provider's list (its saved key and URL), never a URL typed on the form.
    refused = client.post("/api/connections/llm/models", headers=_headers(owner), json={"llm_provider": "openai"})
    assert refused.status_code == 422 and "Choose a provider" in refused.json()["detail"]


def test_avatar_engines_and_voice_models_are_the_workspaces(monkeypatch):
    from app.services import marketing_avatar as av

    monkeypatch.setattr(av.settings, "heygen_default_engine", "avatar_v")
    assert av.clean_options({})["engine"] == "avatar_v" and av.clean_options({"engine": "avatar_iii"})["engine"] == "avatar_iii"
    monkeypatch.setattr(av.settings, "heygen_default_engine", "")
    row = types.SimpleNamespace(options={}, avatar_id="a1", title="t", script="Hello there team.", voice_id="", avatar_type="video")
    with pytest.raises(ValueError, match="Default avatar engine"):
        av.build_request(row)


# Nothing named in code

ROOT = APP.parents[1]
MODEL_NAME = re.compile(r"""["'`](gpt-[0-9][\w.-]*|gpt-4o[\w.-]*|o[0-9]-[\w-]+|claude-[\w.-]+|gemini-[\w.-]+|sonic(-[\w.]+)?|eleven_[\w]+|"""
                        r"""dall-e[\w-]*|gpt-image[\w.-]*|text-embedding[\w-]*|tts-1[\w-]*|whisper-[\w-]+|imagen-[\w.-]+|veo-[\w.-]+|"""
                        r"""avatar_(iii|iv|v))["'`]""")


def _named_models(paths) -> list[str]:
    found = []
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            # A capability check (what a provider's engine can do) is allowed when it says so on the line.
            if MODEL_NAME.search(line) and "capability" not in line:
                found.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:120]}")
    return found


# The one deliberate exception: launch films are always written and directed by one model, pinned in one place.
PINNED = ("backend/app/services/workspace.py", "PINNED_MODELS = ")


def test_no_ai_model_is_named_in_app_code():
    """Every AI, voice, image or avatar model is a workspace choice. A model name in app code is a default in
    disguise (migrations keep history, tests and seeds are data), except the pinned launch-film model."""
    backend = list(APP.rglob("*.py"))
    frontend = [p for folder in ("app", "lib") for p in (ROOT / "frontend" / folder).rglob("*.ts*")]
    found = _named_models(backend + frontend)
    assert [x for x in found if not (x.startswith(PINNED[0] + ":") and PINNED[1] in x)] == []
    assert sum(1 for x in found if x.startswith(PINNED[0] + ":")) == 1  # the pin is the only one


def test_no_ai_key_or_model_is_a_server_setting():
    """No server-wide AI key or model to fall back on: not in the settings, not in the example env."""
    from app.config import Settings

    fields = set(Settings.model_fields)
    assert not {name for name in fields if name.startswith("llm_") and name != "llm_usage"} - {"retention_llm_usage_days"}
    assert "marketing_model" not in fields
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(LLM_|MARKETING_MODEL|CARTESIA_MODEL|ELEVENLABS_MODEL|HEYGEN_DEFAULT_ENGINE)", env, re.MULTILINE)
    assert not MODEL_NAME.search(env.replace("=", "='") + "'")

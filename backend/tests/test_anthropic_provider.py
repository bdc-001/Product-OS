import json

import pytest

from app.clients import llm


@pytest.mark.parametrize("base,url,native", [
    ("https://api.anthropic.com", "https://api.anthropic.com/v1/messages", True),
    ("https://api.anthropic.com/v1", "https://api.anthropic.com/v1/messages", True),
    ("https://api.anthropic.com/v1/messages", "https://api.anthropic.com/v1/messages", True),
    ("https://example.services.ai.azure.com", "https://example.services.ai.azure.com/anthropic/v1/messages", False),
    ("https://example.services.ai.azure.com/anthropic/v1", "https://example.services.ai.azure.com/anthropic/v1/messages", False),
])
@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_messages_endpoint_preserves_origin_effort_and_parses_fenced_json(monkeypatch, base, url, native, effort):
    monkeypatch.setattr("app.services.workspace.resolve_llm", lambda *a: {
        "model": "claude-opus-5-5", "api_key": "test-only-secret", "base_url": base, "protocol": "anthropic"})
    monkeypatch.setattr(llm, "_record_usage", lambda *a: None)
    sent = {}

    class Response:
        status_code = 200
        text = ""

        def raise_for_status(self):
            pass

        def json(self):
            return {"content": [{"type": "thinking", "thinking": "Do not parse this block."},
                                {"type": "text", "text": '```json\n{"ok": true}\n```'}]}

    def post(destination, **kwargs):
        sent.update(url=destination, **kwargs)
        return Response()

    monkeypatch.setattr(llm, "post", post)
    monkeypatch.setattr(llm, "_anthropic_stream", lambda destination, headers, body, **kw: (
        sent.update(url=destination, headers=headers, json=body, streamed=True) or Response().json()))
    assert llm.LLMClient(surface="marketing_writer").complete_json(
        {}, system_prompt="Return JSON", surface="marketing_writer", reasoning_effort=effort) == {"ok": True}
    assert sent["url"] == url
    assert sent["headers"]["x-api-key"] == "test-only-secret"
    assert ("api-key" not in sent["headers"]) is native
    assert sent["json"]["output_config"] == {"effort": effort}
    assert "temperature" not in sent["json"] and "thinking" not in sent["json"]
    assert sent["json"]["messages"][-1]["role"] == "user"
    assert sent.get("streamed", False) is (effort in {"high", "xhigh", "max"})  # long jobs stream


@pytest.mark.parametrize("system, user, reminded", [
    ("You are the PMM. Return {features:[...]} for this batch.", {"release": "r1"}, True),  # gpt-5.5 rejected this
    ("Return JSON with a features list.", {"release": "r1"}, False),
    ("Describe the release.", {"format": "reply as json"}, False),                        # the user message counts too
])
def test_openai_json_mode_always_mentions_json(monkeypatch, system, user, reminded):
    monkeypatch.setattr("app.services.workspace.resolve_llm", lambda *a: {
        "model": "gpt-5.5", "api_key": "test-only-secret", "base_url": "https://api.openai.com/v1", "protocol": "openai"})
    monkeypatch.setattr(llm, "_record_usage", lambda *a: None)
    sent = {}

    class Response:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": '{"ok": true}'}}]}

    monkeypatch.setattr(llm, "post", lambda url, **kwargs: sent.update(kwargs) or Response())
    assert llm.LLMClient(surface="marketing_manager").complete_json(
        user, system_prompt=system, surface="marketing_manager", reasoning_effort="high") == {"ok": True}
    body = sent["json"]
    assert body["response_format"] == {"type": "json_object"}
    assert "json" in " ".join(str(m["content"]) for m in body["messages"]).lower()
    assert body["messages"][0]["content"].endswith(llm.JSON_MODE_REMINDER) is reminded
    assert body["messages"][0]["content"].startswith(system.split(".")[0])  # the task prompt is kept as written



def _sse(*events):
    import json as _json
    return "".join(f"event: {e['type']}\ndata: {_json.dumps(e)}\n\n" for e in events).encode()


def _stream_client(monkeypatch, body: bytes, status: int = 200, seen: dict | None = None):
    import httpx

    def handler(request):
        if seen is not None:
            seen["body"] = request.read()
        return httpx.Response(status, content=body, headers={"content-type": "text/event-stream"})
    monkeypatch.setattr("app.clients.http.client", lambda **kw: httpx.Client(transport=httpx.MockTransport(handler)))


def test_a_streamed_answer_is_rebuilt_like_a_normal_one(monkeypatch):
    seen = {}
    _stream_client(monkeypatch, _sse(
        {"type": "message_start", "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 1200}}},
        {"type": "ping"},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "Plan the page."}},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": '{"html": "<html>'}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": '</html>"}'}},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 640}},
        {"type": "message_stop"},
    ), seen=seen)
    payload = llm._anthropic_stream("https://api.anthropic.com/v1/messages", {"x-api-key": "k"},
                                    {"model": "claude-opus-5-5", "max_tokens": 128000}, timeout=900, surface="marketing_design")
    assert json.loads(seen["body"])["stream"] is True
    assert payload["model"] == "claude-opus-5-5" and payload["stop_reason"] == "end_turn"
    assert payload["usage"] == {"input_tokens": 1200, "output_tokens": 640}
    assert llm._claude_text(payload) == '{"html": "<html></html>"}'     # thinking is kept out of the answer


def test_a_stream_error_event_fails_the_call(monkeypatch):
    _stream_client(monkeypatch, _sse(
        {"type": "message_start", "message": {"model": "claude-opus-5-5", "usage": {}}},
        {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}},
    ))
    with pytest.raises(RuntimeError, match="Overloaded"):
        llm._anthropic_stream("https://api.anthropic.com/v1/messages", {}, {"model": "m"}, timeout=900, surface="marketing_design")


def test_a_stream_http_error_is_raised(monkeypatch):
    import httpx
    _stream_client(monkeypatch, b'{"error": {"message": "bad request"}}', status=400)
    with pytest.raises(httpx.HTTPStatusError):
        llm._anthropic_stream("https://api.anthropic.com/v1/messages", {}, {"model": "m"}, timeout=900, surface="marketing_design")


BUNDLE = {
    "providers": {"openai": {"protocol": "openai", "base_url": "https://api.openai.com/v1"},
                  "anthropic": {"protocol": "anthropic", "base_url": "https://api.anthropic.com/v1"}},
    "routes": {"default": {"provider": "openai", "model": "gpt-6-sol"},
               "docs": {"provider": "anthropic", "model": "claude-opus-5-5"}},
    "provider_keys": {"openai": "sk-openai-test", "anthropic": "sk-ant-test"},
}


def test_a_claude_model_without_its_surface_still_goes_to_anthropic(monkeypatch):
    from app.services import workspace
    monkeypatch.setattr(workspace, "effective_llm", lambda: BUNDLE)
    resolved = workspace.resolve_llm("unknown", "claude-opus-5-5")   # caller passed a model, no surface
    assert (resolved["protocol"], resolved["base_url"], resolved["api_key"]) == ("anthropic", "https://api.anthropic.com/v1", "sk-ant-test")
    default = workspace.resolve_llm("unknown")                         # the default route is untouched
    assert (default["model"], default["base_url"], default["api_key"]) == ("gpt-6-sol", "https://api.openai.com/v1", "sk-openai-test")


def test_the_comms_writer_builds_its_client_for_its_own_route():
    import inspect

    from app.services import comms
    source = inspect.getsource(comms)
    assert "LLMClient(model=model_for(surface), surface=surface)" in source   # key and URL from the docs route


def test_payloads_reach_the_model_as_real_characters_not_escapes(monkeypatch):
    """A model copies \\u escapes into the code it writes; in JSX text they are shown on screen literally."""
    monkeypatch.setattr("app.services.workspace.resolve_llm", lambda *a: {
        "model": "claude-opus-5-5", "api_key": "test-only-secret", "base_url": "https://api.anthropic.com", "protocol": "anthropic"})
    monkeypatch.setattr(llm, "_record_usage", lambda *a: None)
    sent = {}

    class Response:
        status_code = 200
        text = ""

        def raise_for_status(self):
            pass

        def json(self):
            return {"content": [{"type": "text", "text": '{"ok": true}'}]}

    monkeypatch.setattr(llm, "post", lambda destination, **kw: sent.update(kw) or Response())
    llm.LLMClient(surface="marketing_writer").complete_json({"row": "EMI Reminder – Bucket 2", "hint": "Reply…"}, system_prompt="Return JSON",
                                                           surface="marketing_writer", reasoning_effort="low")
    text = json.dumps(sent["json"]["messages"][-1], ensure_ascii=False)
    assert "EMI Reminder – Bucket 2" in text and "Reply…" in text and "\\\\u2013" not in text

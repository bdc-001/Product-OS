"""The models a workspace may choose, loaded live from each provider with the workspace's own key.

Nothing here names a model: the lists come from the providers (OpenAI, Anthropic, OpenRouter and other
OpenAI-compatible servers, Cartesia, ElevenLabs, and the engines HeyGen reports for the account's avatars).
Settings shows them as choices, and Test connection checks that every chosen model is on its list.
"""

from __future__ import annotations

from app.clients.http import get

TIMEOUT = 20


class ModelListError(RuntimeError):
    """The provider's list could not be read; the message says why (shown in Settings)."""


def _json(response, provider: str) -> dict:
    if response.status_code in (401, 403):
        raise ModelListError(f"{provider} refused the key ({response.status_code}). Check the API key.")
    if response.status_code != 200:
        raise ModelListError(f"{provider} answered {response.status_code} for its model list.")
    try:
        return response.json() or {}
    except ValueError as exc:
        raise ModelListError(f"{provider} sent a model list Loop could not read.") from exc


def _sorted(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for item in items:
        if item["id"] and item["id"] not in seen:
            seen.add(item["id"])
            out.append(item)
    return sorted(out, key=lambda item: item["id"].lower())


def text_models(protocol: str, base_url: str, api_key: str, project: str = "") -> list[dict]:
    """[{id, label}] from the provider's own /models list."""
    if not api_key:
        raise ModelListError("Add the API key first.")
    base = (base_url or "").rstrip("/")
    if not base:
        raise ModelListError("Add the provider's API URL first.")
    if protocol == "anthropic":
        url = base if base.endswith("/v1") else base + "/v1"
        items, after = [], None
        for _ in range(10):  # pages of 1,000
            params = {"limit": 1000, **({"after_id": after} if after else {})}
            data = _json(get(f"{url}/models", params=params, headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                             timeout=TIMEOUT), "Anthropic")
            items += [{"id": str(m.get("id") or ""), "label": str(m.get("display_name") or m.get("id") or "")} for m in data.get("data") or []]
            if not data.get("has_more"):
                break
            after = data.get("last_id")
        return _sorted(items)
    headers = {"Authorization": f"Bearer {api_key}"}
    if project:
        headers["OpenAI-Project"] = project
    data = _json(get(f"{base}/models", headers=headers, timeout=TIMEOUT), "The provider")
    return _sorted([{"id": str(m.get("id") or ""), "label": str(m.get("name") or m.get("id") or "")} for m in data.get("data") or []])


def cartesia_models(api_key: str) -> list[dict]:
    if not api_key:
        raise ModelListError("Add the API key first.")
    data = _json(get("https://api.cartesia.ai/models", headers={"X-API-Key": api_key, "Cartesia-Version": "2025-04-16"},
                     timeout=TIMEOUT), "Cartesia")
    return _sorted([{"id": str(m.get("id") or ""), "label": str(m.get("name") or m.get("id") or "")}
                    for m in data.get("data") or [] if str(m.get("capability") or "tts") == "tts"])


def elevenlabs_models(api_key: str) -> list[dict]:
    if not api_key:
        raise ModelListError("Add the API key first.")
    response = get("https://api.elevenlabs.io/v1/models", headers={"xi-api-key": api_key}, timeout=TIMEOUT)
    if response.status_code != 200:
        from app.connections.registry import elevenlabs_problem

        raise ModelListError(elevenlabs_problem(response))
    rows = response.json() or []
    return _sorted([{"id": str(m.get("model_id") or ""), "label": str(m.get("name") or m.get("model_id") or "")}
                    for m in rows if isinstance(m, dict) and m.get("can_do_text_to_speech", True)])


def heygen_engines(api_key: str, base_url: str) -> list[dict]:
    """The avatar engines HeyGen reports for the account's avatars (private and public looks)."""
    if not api_key:
        raise ModelListError("Add the API key first.")
    base = (base_url or "").rstrip("/")
    if not base:
        raise ModelListError("Add the HeyGen API URL first.")
    engines: set[str] = set()
    for ownership in ("private", "public"):
        data = _json(get(f"{base}/v3/avatars/looks", params={"ownership": ownership, "limit": 50},
                         headers={"X-Api-Key": api_key}, timeout=TIMEOUT), "HeyGen")
        for look in data.get("data") or []:
            engines.update(str(e) for e in look.get("supported_api_engines") or [] if e)
    return [{"id": engine, "label": engine.replace("_", " ").title()} for engine in sorted(engines)]


def models_for(provider_id: str, values: dict, *, llm_provider: str = "") -> list[dict]:
    """The list for one connection field. `values` are the connection's values (saved, plus unsaved edits)."""
    if provider_id == "llm":
        providers = values.get("providers") or {}
        meta = providers.get(llm_provider) or {}
        if not meta:
            raise ModelListError("Choose a provider.")
        key = str((values.get("provider_keys") or {}).get(llm_provider) or "")
        from app.services.workspace import PROTOCOL_HOSTS

        protocol = str(meta.get("protocol") or "openai")
        base = str(meta.get("base_url") or "") or PROTOCOL_HOSTS.get(protocol, "")
        return text_models(protocol, base, key, str(meta.get("project") or ""))
    if provider_id == "cartesia":
        return cartesia_models(str(values.get("api_key") or ""))
    if provider_id == "elevenlabs":
        return elevenlabs_models(str(values.get("api_key") or ""))
    if provider_id == "heygen":
        return heygen_engines(str(values.get("api_key") or ""), str(values.get("base_url") or ""))
    raise ModelListError("This connection has no model list.")


def check_chosen(provider_id: str, values: dict, chosen: dict[str, str], *, llm_provider: str = "") -> list[str]:
    """Problems for chosen models that are not on the provider's list (Test connection). `chosen`: label -> id."""
    wanted = {label: model for label, model in chosen.items() if model}
    if not wanted:
        return []
    try:
        available = {item["id"] for item in models_for(provider_id, values, llm_provider=llm_provider)}
    except ModelListError as exc:
        return [str(exc)]
    if not available:
        return []  # a server without a model list (some custom OpenAI-compatible hosts): nothing to compare
    return [f"{label}: \"{model}\" is not available with this key." for label, model in wanted.items() if model not in available]

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Any

from fastapi import Request

from sqlalchemy.exc import IntegrityError

from app.clients.http import post
from app.config import settings
from app.database import SessionLocal
from app.errors import error_detail
from app.models import LlmUsage, UsageDaily
from app.services.prompts import parse_json_object, prompt_preamble, temperature_for
from app.services.time_window import now_local


SYSTEM_PROMPT = prompt_preamble()
DOCS_SURFACES = {
    "comms_doc",
    "release_notes",
    "release_evidence",
    "newsletter",
    "artifact",
    "artifact_content",
    "artifact_brief",
    "artifact_polish",
}
HTML_SURFACES = {"artifact_brief", "artifact_polish"}
LUNA_SURFACES = {"copilot"}
log = logging.getLogger(__name__)


JSON_MODE_REMINDER = "Reply with one valid JSON object."


class LLMJsonError(RuntimeError):
    """Final failure from chat_json after retries. Callers fall back to heuristics."""


def _is_gpt5(model: str) -> bool:
    """OpenAI reasoning models (gpt-5 and later, o-series): they take `reasoning_effort` and reject any
    `temperature` but the default (HTTP 400 "Unsupported value: 'temperature'")."""
    name = (model or "").lower().split("/")[-1]
    match = re.match(r"gpt-(\d+)", name)
    if match:
        return int(match.group(1)) >= 5
    return bool(re.match(r"o\d", name))


def _is_claude(model: str) -> bool:
    return "claude" in (model or "").lower()


def _record_usage(surface: str, model: str, usage: dict | None) -> None:
    if not usage:
        return
    prompt = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    completion = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    total = int(usage.get("total_tokens") or (prompt + completion))
    db = SessionLocal()
    try:
        surface, model = (surface or "unknown")[:64], (model or "")[:128]
        db.add(LlmUsage(surface=surface, model=model, prompt_tokens=prompt, completion_tokens=completion,
                        total_tokens=total, created_at=datetime.utcnow()))
        db.commit()
        # Daily totals are per workspace-local day (what a person calls "today").
        _add_daily(db, now_local().strftime("%Y-%m-%d"), surface, model, prompt, completion, total)
    except Exception as exc:
        log.warning("Could not record LLM usage for surface %s model %s: %s", surface, model, error_detail(exc))
        db.rollback()
    finally:
        db.close()


def _add_daily(db, day: str, surface: str, model: str, prompt: int, completion: int, total: int) -> None:
    """Add one call to the workspace's daily total per user (kept after the per-call rows expire)."""
    from app import context

    user_id = getattr(context.current(), "user_id", None) or 0
    for attempt in range(2):
        row = (db.query(UsageDaily).filter(UsageDaily.day == day, UsageDaily.surface == surface, UsageDaily.model == model,
                                           UsageDaily.user_id == user_id)
               .with_for_update().first())
        if row is None:
            row = UsageDaily(day=day, surface=surface, model=model, user_id=user_id, calls=0, prompt_tokens=0, completion_tokens=0, total_tokens=0)
            db.add(row)
        row.calls += 1
        row.prompt_tokens += prompt
        row.completion_tokens += completion
        row.total_tokens += total
        row.updated_at = datetime.utcnow()
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()  # another call created today's row first; add to it
            if attempt:
                raise


def _claude_text(payload: dict) -> str:
    bits = []
    for item in payload.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            bits.append(str(item.get("text") or ""))
    return "\n".join(bits).strip()


def _anthropic_stream(url: str, headers: dict, body: dict, *, timeout: int, surface: str) -> dict:
    """POST a Messages request with `stream: true` and rebuild the payload a non-streamed call returns.

    A non-streamed answer arrives only when Claude has finished thinking and writing, so a long design job
    (a two-page brief at high effort) was lost whole when the read timeout ran out. Streamed, the connection
    stays alive (thinking deltas and pings) and `timeout` limits silence, not the whole job; a total cap of
    twice the timeout still stops a stuck call.
    """
    import time

    import httpx

    from app.clients.http import client

    started = time.monotonic()
    deadline = started + max(timeout, 900) * 2
    payload: dict[str, Any] = {"model": body.get("model"), "content": [], "usage": {}, "stop_reason": None}
    blocks: dict[int, dict] = {}
    silence = httpx.Timeout(connect=30, write=60, pool=30, read=max(timeout, 600))
    with client(timeout=silence) as session:
        with session.stream("POST", url, json={**body, "stream": True}, headers=headers) as response:
            if response.status_code >= 400:
                response.read()
                log.error("anthropic %s surface=%s body=%s", response.status_code, surface, error_detail(response.text, 1500))
                response.raise_for_status()
            for line in response.iter_lines():
                if time.monotonic() > deadline:
                    raise TimeoutError(f"{surface} took longer than {int(deadline - started)}s")
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except ValueError:
                    continue
                kind = event.get("type")
                if kind == "message_start":
                    message = event.get("message") or {}
                    payload["model"] = message.get("model") or payload["model"]
                    payload["usage"].update(message.get("usage") or {})
                elif kind == "content_block_start":
                    blocks[int(event.get("index", len(blocks)))] = dict(event.get("content_block") or {})
                elif kind == "content_block_delta":
                    block = blocks.setdefault(int(event.get("index", 0)), {"type": "text", "text": ""})
                    delta = event.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        block["text"] = str(block.get("text") or "") + str(delta.get("text") or "")
                    elif delta.get("type") == "thinking_delta":
                        block["thinking"] = str(block.get("thinking") or "") + str(delta.get("thinking") or "")
                elif kind == "message_delta":
                    payload["stop_reason"] = (event.get("delta") or {}).get("stop_reason") or payload["stop_reason"]
                    payload["usage"].update(event.get("usage") or {})
                elif kind == "error":
                    detail = error_detail(json.dumps(event.get("error") or {}), 300)
                    log.error("anthropic stream error surface=%s: %s", surface, detail)
                    raise RuntimeError(f"The AI provider stopped the answer: {detail}")
                elif kind == "message_stop":
                    break
    payload["content"] = [blocks[index] for index in sorted(blocks)]
    log.info("anthropic stream surface=%s seconds=%.0f", surface, time.monotonic() - started)
    return payload


def _thinking_tokens(usage: dict | None) -> int:
    if not isinstance(usage, dict):
        return 0
    details = usage.get("output_tokens_details") if isinstance(usage.get("output_tokens_details"), dict) else {}
    return int(details.get("thinking_tokens") or 0)


def _html_from_model_text(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:html|json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text).strip()
    lower = text.lower()
    start = lower.find("<!doctype")
    if start < 0:
        start = lower.find("<html")
    if start < 0:
        return ""
    html = text[start:]
    end = html.lower().rfind("</html>")
    if end >= 0:
        html = html[: end + len("</html>")]
    return html.strip()


def _anthropic_system(system: str, surface: str) -> str:
    text = (system or "").rstrip()
    if surface in HTML_SURFACES:
        return text
    return text + "\n\nRespond with a single JSON object only. No markdown."


class AiNotConfigured(RuntimeError):
    """The workspace has no usable AI models (no provider, no Default model, or no key). The API answers 409 with
    code "ai_not_configured" (app/main.py); pipelines that need AI are blocked before they start."""


class LLMClient:
    def __init__(self, model: str | None = None, surface: str = "unknown") -> None:
        from app.services.workspace import resolve_llm

        resolved = resolve_llm(surface, model)
        self.model = (resolved.get("model") or "").strip()
        self.api_key = (resolved.get("api_key") or "").strip()
        self.base_url = (resolved.get("base_url") or "").rstrip("/")
        self.protocol = (resolved.get("protocol") or "openai").strip() or "openai"

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model and self.base_url)

    def require(self) -> None:
        if not self.configured:
            from app.services.workspace import AI_NOT_SET_UP, ai_status

            ready, why = ai_status()
            raise AiNotConfigured(why if not ready else AI_NOT_SET_UP)

    def complete_json(
        self,
        user_payload: dict[str, Any] | str | None = None,
        system_prompt: str | None = None,
        max_chars: int = 24000,
        images: list[dict] | None = None,
        timeout: int = 90,
        reasoning_effort: str | None = None,
        surface: str = "unknown",
        temperature: float | None = None,
        user_text: str | None = None,
    ) -> dict:
        self.require()
        chunks = []
        if user_text:
            chunks.append(str(user_text).strip())
        if isinstance(user_payload, str) and user_payload.strip():
            chunks.append(user_payload.strip())
        elif isinstance(user_payload, dict) and user_payload:
            # real characters, never \\u escapes: a model copies escapes into its output, and an escape written into JSX text
            # or an attribute string ("Reply\\u2026") is shown on screen literally
            chunks.append(json.dumps(user_payload, default=str, ensure_ascii=False))
        from app.services.prompts import render_prompt

        text = render_prompt("\n\n".join(chunks)[:max_chars]) or "{}"
        system = render_prompt(system_prompt or SYSTEM_PROMPT)
        if self.protocol == "anthropic":
            return self._complete_anthropic(
                text,
                system,
                surface=surface,
                temperature=temperature,
                timeout=timeout,
                reasoning_effort=reasoning_effort,
                images=images,
            )
        return self._complete_openai(
            text,
            system,
            images=images,
            timeout=timeout,
            reasoning_effort=reasoning_effort,
            surface=surface,
            temperature=temperature,
        )

    def _complete_openai(
        self,
        text: str,
        system: str,
        *,
        images: list[dict] | None,
        timeout: int,
        reasoning_effort: str | None,
        surface: str,
        temperature: float | None,
    ) -> dict:
        user_content: Any = text
        vision = [item for item in (images or []) if isinstance(item, dict) and item.get("url")]
        if vision:
            user_content = [{"type": "text", "text": text}]
            for item in vision[:4]:
                user_content.append({"type": "image_url", "image_url": {"url": item["url"]}})
            timeout = max(timeout, 120)
        if surface in HTML_SURFACES:
            return self._stream_openai_html(system, user_content, timeout=timeout,
                                            reasoning_effort=reasoning_effort, surface=surface, temperature=temperature)
        # OpenAI's JSON mode rejects a request (HTTP 400) unless a message contains the word "json";
        # newer models such as gpt-5.5 enforce it. Many task prompts describe the shape without the word.
        if "json" not in f"{system}\n{text}".lower():
            system = f"{system.rstrip()}\n\n{JSON_MODE_REMINDER}" if system.strip() else JSON_MODE_REMINDER
        body: dict[str, Any] = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
        }
        if _is_gpt5(self.model):
            body["reasoning_effort"] = reasoning_effort or "low"
        else:
            body["temperature"] = temperature if temperature is not None else temperature_for(surface)
        response = post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
        _record_usage(surface, self.model, payload.get("usage") if isinstance(payload, dict) else None)
        content = payload["choices"][0]["message"]["content"]
        parsed = parse_json_object(content)
        if not parsed:
            raise RuntimeError("LLM returned JSON that could not be parsed object-wise.")
        return parsed

    def _stream_openai_html(self, system: str, user_content: Any, *, timeout: int, reasoning_effort: str | None,
                            surface: str, temperature: float | None) -> dict:
        """A whole HTML document from an OpenAI model: plain text (no JSON mode) and streamed.

        Asking for the page inside JSON made the model escape every character of a long document, and a
        non-streamed answer arrives only when complete, so the request timed out before the page was
        written. Streaming keeps the connection alive while the model writes; `timeout` limits how long
        it may stay silent (reasoning happens before the first token), and the whole call is capped too.
        """
        import time

        import httpx

        from app.clients.http import client

        body: dict[str, Any] = {
            "model": self.model,
            "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_content}],
        }
        if _is_gpt5(self.model):
            body["reasoning_effort"] = reasoning_effort or "low"
        else:
            body["temperature"] = temperature if temperature is not None else temperature_for(surface)
        deadline = time.monotonic() + max(timeout, 900) * 2
        started, parts, usage = time.monotonic(), [], None
        silence = httpx.Timeout(connect=30, write=60, pool=30, read=max(timeout, 600))
        with client(timeout=silence) as session:
            with session.stream("POST", f"{self.base_url}/chat/completions", json=body, headers={
                "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
            }) as response:
                if response.status_code >= 400:
                    response.read()
                    log.error("openai %s surface=%s body=%s", response.status_code, surface, error_detail(response.text, 1500))
                    response.raise_for_status()
                for line in response.iter_lines():
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"{surface} took longer than {int(deadline - started)}s")
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except ValueError:
                        continue
                    if event.get("usage"):
                        usage = event["usage"]
                    for choice in event.get("choices") or []:
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            parts.append(piece)
        raw = "".join(parts)
        _record_usage(surface, self.model, usage)
        log.info("openai html surface=%s model=%s seconds=%.0f chars=%s out=%s", surface, self.model,
                 time.monotonic() - started, len(raw), (usage or {}).get("completion_tokens"))
        html = _html_from_model_text(raw)
        if html:
            return {"html": html}
        parsed = parse_json_object(raw)
        if parsed:
            return parsed
        raise RuntimeError(f"{surface}: the model returned no HTML document.")

    def _complete_anthropic(
        self,
        text: str,
        system: str,
        *,
        surface: str,
        temperature: float | None,
        timeout: int,
        reasoning_effort: str | None = None,
        images: list[dict] | None = None,
    ) -> dict:
        _ = temperature
        effort = (reasoning_effort or "").strip().lower()
        if effort not in {"low", "medium", "high", "xhigh", "max"}:
            effort = "high" if (surface or "") in DOCS_SURFACES else "low"
        # Anthropic requires max_tokens. HTML documents need the Foundry output
        # ceiling even at medium effort — 8192 truncates a two-page brief.
        max_tokens = 128_000 if effort in {"high", "xhigh", "max"} or surface in HTML_SURFACES else 8192
        user_content: Any = _anthropic_user_content(text, images)
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "output_config": {"effort": effort},
            "system": _anthropic_system(system, surface),
            "messages": [{"role": "user", "content": user_content}],
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        # Native Anthropic and Azure Foundry expose different Messages paths.
        # Keep the configured origin; never reroute credentials to another host.
        from urllib.parse import urlsplit
        base = self.base_url.rstrip("/")
        if urlsplit(base).hostname == "api.anthropic.com":
            url = base if base.endswith("/v1/messages") else (base + "/messages" if base.endswith("/v1") else base + "/v1/messages")
        else:
            headers["api-key"] = self.api_key
            url = base if base.endswith("/messages") else base + ("/messages" if base.endswith("/anthropic/v1") else "/anthropic/v1/messages")
        wait = max(timeout, 300 if effort in {"xhigh", "max"} else 180 if effort == "high" or surface in HTML_SURFACES else 120)
        if max_tokens >= 128_000:
            # Long jobs (high effort, HTML pages) stream, so the timeout limits silence, not total time.
            payload = _anthropic_stream(url, headers, body, timeout=wait, surface=surface)
        else:
            response = post(url, headers=headers, json=body, timeout=wait)
            if response.status_code >= 400:
                log.error("anthropic %s surface=%s body=%s", response.status_code, surface, (response.text or "")[:1500])
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict):
            payload = {}
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        _record_usage(surface, str(payload.get("model") or self.model), usage)
        raw = _claude_text(payload)
        think = _thinking_tokens(usage)
        log.info(
            "anthropic surface=%s requested=%s returned=%s stop=%s effort=%s in=%s out=%s think=%s chars=%s",
            surface,
            self.model,
            payload.get("model") or self.model,
            payload.get("stop_reason"),
            effort,
            usage.get("input_tokens"),
            usage.get("output_tokens"),
            think,
            len(raw),
        )
        if think:
            log.warning("anthropic thinking_tokens=%s may have squeezed JSON for surface=%s", think, surface)
        if surface in HTML_SURFACES:
            log.info(
                "%s output_tokens=%s max_tokens=%s stop=%s chars=%s",
                surface,
                usage.get("output_tokens"),
                max_tokens,
                payload.get("stop_reason"),
                len(raw),
            )
        if payload.get("stop_reason") == "max_tokens":
            log.error(
                "anthropic truncated surface=%s out=%s max_tokens=%s",
                surface,
                usage.get("output_tokens"),
                max_tokens,
            )
        parsed = parse_json_object(raw)
        # Older prefilling providers sometimes omit the opening brace. Try this
        # only after normal parsing; prefixing fenced JSON corrupts valid output.
        if not parsed and re.match(r'^\s*"[^"\n]+"\s*:', raw):
            parsed = parse_json_object("{" + raw)
        html = _html_from_model_text(raw) if surface in HTML_SURFACES else ""
        if html:
            return {"html": html}
        if parsed:
            return parsed
        log.error("anthropic JSON parse failed surface=%s stop=%s raw=%s", surface, payload.get("stop_reason"), raw[:4000])
        raise RuntimeError("LLM returned JSON that could not be parsed object-wise.")


def model_for(surface: str) -> str:
    """The workspace's model for this task ("" when AI is not set up)."""
    from app.services.workspace import resolve_llm

    return (resolve_llm(surface).get("model") or "").strip()


def _anthropic_user_content(text: str, images: list[dict] | None) -> Any:
    blocks = []
    for item in (images or [])[:8]:
        if not isinstance(item, dict):
            continue
        data = str(item.get("data") or "").strip()
        media = str(item.get("media_type") or "image/png").strip() or "image/png"
        if not data:
            continue
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": media, "data": data}})
    if not blocks:
        return text
    blocks.append({"type": "text", "text": text})
    return blocks


def chat_json(
    surface: str,
    system: str,
    payload: dict,
    temperature: float | None = None,
    max_retries: int = 1,
    max_chars: int = 16000,
    timeout: int = 90,
    reasoning_effort: str | None = None,
    images: list[dict] | None = None,
) -> dict:
    """JSON Chat Completions with per-surface logging. Raises LLMJsonError on final failure."""
    client = LLMClient(model=model_for(surface), surface=surface)
    client.require()  # not set up: AiNotConfigured, never a silent fallback
    last: Exception | None = None
    attempts = max(0, max_retries) + 1
    for _ in range(attempts):
        try:
            parsed = client.complete_json(
                payload,
                system_prompt=system,
                max_chars=max_chars,
                timeout=timeout,
                surface=surface,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
                images=images,
            )
            if parsed:
                return parsed
            last = RuntimeError("LLM returned empty JSON object")
        except AiNotConfigured:
            raise
        except Exception as exc:
            last = exc
    raise LLMJsonError(str(last) if last else "LLM JSON call failed") from last


async def require_ai_models(request: Request) -> None:
    """FastAPI dependency for page actions that call AI models directly (not through a pipeline): 409
    ai_not_configured when the workspace has not set them up, instead of a quiet non-AI fallback. It signs the
    caller in itself, so the check sees their workspace whatever order the route lists its dependencies in."""
    from app import context
    from app.auth import _resolve
    from app.services.workspace import ai_status

    from fastapi.concurrency import run_in_threadpool

    _principal, ctx = await run_in_threadpool(_resolve, request)
    with context.use(ctx):
        ready, why = ai_status()
    if not ready:
        raise AiNotConfigured(why)

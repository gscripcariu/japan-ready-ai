"""Fireworks AI inference client (the APPLICATION runtime).

Important distinction (see docs/adr/0002-nexus-vs-inference.md):
  * Fireworks Nexus  = the coding-agent infrastructure the TEAM uses to BUILD this repo.
  * This client      = the inference API the PRODUCT calls at runtime.
Calls made here are not Nexus usage and must never be reported as such.

The client uses the OpenAI-compatible Chat Completions endpoint with
`response_format = {"type": "json_schema", ...}` so every answer is valid JSON
matching a Pydantic model. The schema is ALSO described in the prompt, as the
Fireworks docs recommend.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from core.config import Settings, get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


# Preferred model families, best first, used when the configured model is not available
# to this account (Fireworks answers 404 for an unknown or retired model id).
PREFERRED_FAMILIES = ("kimi", "deepseek", "glm", "qwen", "gpt-oss", "llama", "minimax")
_resolved_models: dict[str, str] = {}  # configured id -> id that actually works, per process


def list_available_models(settings: Settings, transport: httpx.BaseTransport | None = None) -> list[str]:
    """Model ids the account can call (OpenAI-compatible GET /models). Never returns the key."""
    headers = {"Authorization": f"Bearer {settings.fireworks_api_key}"}
    with httpx.Client(base_url=settings.fireworks_base_url, timeout=20, transport=transport) as client:
        resp = client.get("/models", headers=headers)
    resp.raise_for_status()
    data = resp.json()
    items = data.get("data", data if isinstance(data, list) else [])
    return [m["id"] if isinstance(m, dict) else str(m) for m in items]


def pick_fallback_model(available: list[str], exclude: str = "") -> str | None:
    """Choose the best chat model from the list, by family preference. Skips embedding/image/audio models."""
    skip = ("embed", "rerank", "whisper", "flux", "image", "vision-only", "tts", "stable-diffusion")
    chat = [m for m in available if m != exclude and not any(k in m.lower() for k in skip)]
    for fam in PREFERRED_FAMILIES:
        for m in chat:
            if fam in m.lower():
                return m
    return chat[0] if chat else None


class LLMClient:
    """One method: generate a validated Pydantic object.

    In mock mode `mock_factory()` is returned instead of calling the network,
    which makes the whole pipeline testable offline and free.
    """

    def __init__(self, settings: Settings | None = None, transport: httpx.BaseTransport | None = None):
        self.settings = settings or get_settings()
        self._transport = transport
        self.calls: list[dict] = []  # lightweight telemetry for the demo "technology" screen

    @property
    def mode(self) -> str:
        return self.settings.jra_mode

    def generate(
        self,
        *,
        agent: str,
        system: str,
        user: str,
        output_model: type[T],
        mock_factory: Callable[[], T],
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> T:
        if self.settings.is_mock:
            started = time.perf_counter()
            result = mock_factory()
            self.calls.append({"agent": agent, "mode": "mock", "ms": int((time.perf_counter() - started) * 1000)})
            return result
        wanted = model or self.settings.fireworks_model
        return self._call_fireworks(
            agent=agent, system=system, user=user, output_model=output_model,
            model=_resolved_models.get(wanted, wanted), temperature=temperature, max_tokens=max_tokens,
        )

    # ------------------------------------------------------------------
    def _call_fireworks(self, *, agent, system, user, output_model, model, temperature, max_tokens):
        if not self.settings.fireworks_api_key:
            raise LLMError("FIREWORKS_API_KEY is not set. Use JRA_MODE=mock or add your key to .env.")

        schema = output_model.model_json_schema()
        system_with_schema = (
            f"{system}\n\nReturn ONLY a JSON object that matches this JSON Schema:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        payload = {
            "model": model,
            "temperature": temperature,
            # Current Fireworks models reason before answering, and reasoning tokens count toward
            # max_tokens; leave room so the JSON answer is never cut off (finish_reason=length).
            "max_tokens": max(max_tokens, self.settings.fireworks_min_max_tokens),
            "messages": [
                {"role": "system", "content": system_with_schema},
                {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": output_model.__name__, "schema": schema},
            },
        }
        headers = {"Authorization": f"Bearer {self.settings.fireworks_api_key}"}
        last_err: Exception | None = None
        configured = model
        tried_fallback = False
        dropped_format = False

        attempt = -1
        free_retries = 2  # a model switch or dropping response_format does not use up a retry
        while attempt < self.settings.fireworks_max_retries:
            attempt += 1
            started = time.perf_counter()
            try:
                with httpx.Client(
                    base_url=self.settings.fireworks_base_url,
                    timeout=self.settings.fireworks_timeout_s,
                    transport=self._transport,
                ) as client:
                    resp = client.post("/chat/completions", json=payload, headers=headers)
                if resp.status_code == 404 and not tried_fallback:
                    # Unknown or retired model id: ask Fireworks what this account can use.
                    tried_fallback = True
                    alt = pick_fallback_model(list_available_models(self.settings, self._transport), exclude=model)
                    if alt:
                        log.warning("Model %s not found (404); switching to %s", model, alt)
                        _resolved_models[configured] = alt
                        model = payload["model"] = alt
                        attempt -= 1 if free_retries > 0 else 0
                        free_retries -= 1
                        continue
                if resp.status_code == 400 and not dropped_format and "response_format" in resp.text:
                    # Model does not support json_schema: the schema is also in the prompt, so retry without it.
                    dropped_format = True
                    payload.pop("response_format", None)
                    attempt -= 1 if free_retries > 0 else 0
                    free_retries -= 1
                    continue
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise LLMError(f"Fireworks HTTP {resp.status_code}: {resp.text[:300]}")
                if resp.status_code >= 400:
                    raise LLMError(f"Fireworks HTTP {resp.status_code} for model {model}: {resp.text[:300]}")
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                result = output_model.model_validate_json(_strip_fences(content))
                usage = data.get("usage", {})
                self.calls.append({
                    "agent": agent, "mode": "live", "model": model, "attempt": attempt + 1,
                    "ms": int((time.perf_counter() - started) * 1000),
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                })
                return result
            except (httpx.HTTPError, LLMError, ValidationError, KeyError, json.JSONDecodeError) as err:
                last_err = err
                log.warning("Fireworks call for %s failed (attempt %s): %s", agent, attempt + 1, err)
                time.sleep(min(2 ** attempt, 8))
        raise LLMError(f"{agent}: Fireworks call failed after retries: {last_err}")


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return t.strip()

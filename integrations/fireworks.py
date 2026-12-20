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
        return self._call_fireworks(
            agent=agent, system=system, user=user, output_model=output_model,
            model=model or self.settings.fireworks_model, temperature=temperature, max_tokens=max_tokens,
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
            "max_tokens": max_tokens,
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

        for attempt in range(self.settings.fireworks_max_retries + 1):
            started = time.perf_counter()
            try:
                with httpx.Client(
                    base_url=self.settings.fireworks_base_url,
                    timeout=self.settings.fireworks_timeout_s,
                    transport=self._transport,
                ) as client:
                    resp = client.post("/chat/completions", json=payload, headers=headers)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise LLMError(f"Fireworks HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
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

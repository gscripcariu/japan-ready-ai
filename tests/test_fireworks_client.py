import json

import httpx
import pytest
from pydantic import BaseModel

from core.config import Settings
from integrations.fireworks import LLMClient, LLMError


class Out(BaseModel):
    winner: str


def live(transport) -> LLMClient:
    s = Settings(jra_mode="live", fireworks_api_key="test-key", fireworks_max_retries=1)
    return LLMClient(s, transport=transport)


def test_sends_json_schema_and_validates_answer():
    seen = {}

    def handler(request: httpx.Request):
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"winner": "honey"}'}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 3}})

    out = live(httpx.MockTransport(handler)).generate(
        agent="t", system="s", user="u", output_model=Out, mock_factory=lambda: Out(winner="mock"))
    assert out.winner == "honey"
    assert seen["body"]["response_format"]["type"] == "json_schema"
    assert seen["body"]["response_format"]["json_schema"]["name"] == "Out"
    assert seen["auth"] == "Bearer test-key"


def test_invalid_json_is_retried_then_raises(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})

    with pytest.raises(LLMError):
        live(httpx.MockTransport(handler)).generate(
            agent="t", system="s", user="u", output_model=Out, mock_factory=lambda: Out(winner="m"))
    assert calls["n"] == 2


def test_mock_mode_never_touches_network():
    def handler(request):
        raise AssertionError("network called in mock mode")

    c = LLMClient(Settings(jra_mode="mock"), transport=httpx.MockTransport(handler))
    assert c.generate(agent="t", system="s", user="u", output_model=Out,
                      mock_factory=lambda: Out(winner="m")).winner == "m"


def test_live_mode_without_key_fails_clearly():
    with pytest.raises(LLMError, match="FIREWORKS_API_KEY"):
        LLMClient(Settings(jra_mode="live", fireworks_api_key="")).generate(
            agent="t", system="s", user="u", output_model=Out, mock_factory=lambda: Out(winner="m"))

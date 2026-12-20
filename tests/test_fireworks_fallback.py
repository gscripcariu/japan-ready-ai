import httpx
from pydantic import BaseModel

from core.config import Settings
from integrations import fireworks
from integrations.fireworks import LLMClient, pick_fallback_model


class Out(BaseModel):
    name: str


def test_pick_fallback_prefers_known_chat_families():
    avail = ["accounts/fireworks/models/nomic-embed", "accounts/fireworks/models/llama-x",
             "accounts/fireworks/models/deepseek-v4p1-flash"]
    assert pick_fallback_model(avail) == "accounts/fireworks/models/deepseek-v4p1-flash"
    assert pick_fallback_model([]) is None


def test_unknown_model_falls_back_and_unsupported_format_is_dropped(monkeypatch):
    fireworks._resolved_models.clear()
    monkeypatch.setattr(fireworks.time, "sleep", lambda *_: None)
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "accounts/fireworks/models/glm-5p3"}]})
        body = req.read().decode()
        seen.append(body)
        if "missing-model" in body:
            return httpx.Response(404, json={"error": "model not found"})
        if "response_format" in body:
            return httpx.Response(400, text='{"error":"response_format json_schema not supported"}')
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"name": "ok"}'}}]})

    s = Settings(jra_mode="live", fireworks_api_key="k", fireworks_model="accounts/fireworks/models/missing-model")
    out = LLMClient(s, transport=httpx.MockTransport(handler)).generate(
        agent="t", system="s", user="u", output_model=Out, mock_factory=lambda: Out(name="mock"))
    assert out.name == "ok"
    assert fireworks._resolved_models == {"accounts/fireworks/models/missing-model": "accounts/fireworks/models/glm-5p3"}
    fireworks._resolved_models.clear()

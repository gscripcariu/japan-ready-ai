"""agents/copilot.py — retrieval over job artifacts, grounded answers, citation validation."""
import json

import httpx
import pytest

from agents.copilot import NO_EVIDENCE, Passage, answer, bm25_rank, build_passages, tokenize
from agents.planner import initial_tasks
from agents.registry import HANDLERS
from core.config import Settings
from core.contracts import Artifact, Project
from core.demo import DEMO_COMPANY
from integrations.fireworks import LLMClient
from tests.v2.fakes import run_dag


@pytest.fixture(scope="module")
def workspace():
    run = run_dag(HANDLERS, initial_tasks, Project(company=DEMO_COMPANY), Settings(jra_mode="mock", search_provider="none"))
    return run.store, run.job.id


def test_passages_cover_every_artifact_kind(workspace):
    store, job = workspace
    refs = [p.ref for p in build_passages(store.list_artifacts(job))]
    for prefix in ("producer_profile:", "product_intel:p1", "regulatory:p1#1", "market:p1", "pricing:p1",
                   "specsheet:p1", "dossier:", "match:", "proposal:", "followup:main", "qa:main", "next_actions:main"):
        assert any(r.startswith(prefix) for r in refs), prefix
    assert any(r.startswith("ev_") for r in refs)   # evidence keeps its own id


def test_malformed_artifacts_are_skipped():
    bad = Artifact(job_id="j", kind="pricing", key="p1", data={"nonsense": True})
    assert build_passages([bad]) == []


def test_tokenizer_handles_japanese_and_stopwords():
    assert tokenize("What is the landed cost?") == ["landed", "cost"]
    assert "規格" in tokenize("商品規格書")


def test_bm25_prefers_the_specific_passage():
    ps = [Passage("a", "Pricing", "landed cost shelf price yen"), Passage("b", "Honey", "honey from Romania"),
          Passage("c", "Other", "nothing relevant here")]
    ranked = bm25_rank("landed cost", ps)
    assert [p.ref for _, p in ranked] == ["a"]


def test_mock_answer_is_extractive_and_cited(workspace):
    store, job = workspace
    settings = Settings(jra_mode="mock")
    res = answer(store, settings, job, "What is the estimated landed cost and shelf price?")
    assert res.grounded and res.mode == "mock"
    assert res.citations[0].ref.startswith("pricing:p")  # the demo company has several products
    assert "¥" in res.answer and "[1]" in res.answer
    reg = answer(store, settings, job, "Which import notification does the Food Sanitation Act require?")
    assert reg.grounded and reg.citations[0].ref.startswith("regulatory:p")
    assert reg.citations[0].url.startswith("https://www.mhlw.go.jp/")


def test_no_evidence_is_honest(workspace):
    store, job = workspace
    res = answer(store, Settings(jra_mode="mock"), job, "Who won the football world cup?")
    assert not res.grounded and res.answer == NO_EVIDENCE and res.citations == []
    empty = answer(store, Settings(jra_mode="mock"), "job_unknown", "What is the landed cost?")
    assert not empty.grounded


def _llm(reply: dict) -> tuple[LLMClient, list[dict]]:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        assert body["response_format"]["json_schema"]["name"] == "CopilotDraft"
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}], "usage": {}})

    settings = Settings(jra_mode="live", fireworks_api_key="test", fireworks_max_retries=0)
    return LLMClient(settings, transport=httpx.MockTransport(handler)), seen


def test_live_answer_drops_invalid_citations(workspace):
    store, job = workspace
    llm, seen = _llm({"answer": "The shelf price is an estimate [1][99].", "citations": [1, 99, 1], "grounded": True})
    res = answer(store, llm.settings, job, "What is the estimated shelf price?", llm=llm)
    assert res.grounded and res.mode == "live"
    assert len(res.citations) == 1 and res.citations[0].ref.startswith("pricing:p")   # [99] dropped, duplicate merged
    assert "[99]" not in res.answer and "[1]" in res.answer
    prompt = seen[0]["messages"][1]["content"]
    assert "PASSAGES:" in prompt and f"[1] ({res.citations[0].ref}" in prompt


def test_live_answer_without_valid_citations_is_not_grounded(workspace):
    store, job = workspace
    llm, _ = _llm({"answer": "Probably 5,000 yen.", "citations": [42], "grounded": True})
    res = answer(store, llm.settings, job, "What is the estimated shelf price?", llm=llm)
    assert not res.grounded and res.answer == NO_EVIDENCE and res.citations == []
    llm2, _ = _llm({"answer": "Not in the workspace.", "citations": [1], "grounded": False})
    assert not answer(store, llm2.settings, job, "What is the estimated shelf price?", llm=llm2).grounded


def test_live_mode_skips_the_model_when_nothing_is_retrieved(workspace):
    store, job = workspace
    llm, seen = _llm({"answer": "x", "citations": [1], "grounded": True})
    res = answer(store, llm.settings, job, "Who won the football world cup?", llm=llm)
    assert not res.grounded and seen == []

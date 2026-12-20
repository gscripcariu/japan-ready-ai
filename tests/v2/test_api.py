"""HTTP API tests with an injected engine and FAKE handlers (independent of the real agents)."""
from __future__ import annotations

import sys
import time
import types
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.config import Settings
from core.contracts import (
    CandidateList,
    CopilotAnswer,
    HandlerResult,
    LandedCostInput,
    LandedCostScenario,
    MatchResult,
    ProductIntelligence,
    Project,
    Proposal,
    ProspectCandidate,
    ProspectDossier,
    Report,
    Task,
    TaskSpec,
)
from core.engine import Engine
from core.runtime import TaskContext
from core.schemas import FactorScore, FitFactors
from core.store import LocalStore

CLEAN_BODY = ("拝啓　貴社ますますご清栄のこととお慶び申し上げます。弊社はルーマニアの蜂蜜生産者でございます。"
              "貴社のお取り扱い商品を拝見し、ご連絡いたしました。ご検討いただけますと幸いです。敬具")
PLACEHOLDER_BODY = CLEAN_BODY.replace("敬具", "担当者：【要確認：担当者名】　敬具")
RELATIONSHIP_BODY = "いつもお世話になっております。" + CLEAN_BODY

NAMES = {"intake": "Intake Agent", "dossier": "Buyer Intelligence", "match": "Matchmaking", "proposal": "Localization",
         "report": "Report Writer"}


# =============================================================================
# Fake agents
# =============================================================================
class FakeLLM:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []


def _cand(pid: str, name: str) -> ProspectCandidate:
    return ProspectCandidate(id=pid, name=name, channel_type="importer", is_illustrative=True,
                             discovery_reason="Illustrative test prospect")


def _match(c: ProspectCandidate, score: float, tier: str) -> MatchResult:
    f = FactorScore(score=int(score), rationale="test")
    return MatchResult(prospect_id=c.id, prospect_name=c.name, score=score, tier=tier, rationale="test",
                       missing_information=[], factors=FitFactors(product_category_fit=f, channel_compatibility=f,
                                                                  market_positioning=f, distribution_capability=f,
                                                                  regional_relevance=f, evidence_quality=f))


CANDS = {pid: _cand(pid, name) for pid, name in
         [("pr_a", "Alpha Foods (illustrative)"), ("pr_b", "Beta Trading (illustrative)"),
          ("pr_c", "Gamma Imports (illustrative)"), ("pr_d", "Delta Distribution (illustrative)")]}


def planner(project: Project) -> list[TaskSpec]:
    return [TaskSpec(key="intake", kind="intake")]


def intake(ctx: TaskContext, task: Task) -> HandlerResult:
    ctx.llm.calls.append({"agent": "intake", "mode": "live", "model": "accounts/test/models/m1",
                          "prompt_tokens": 100, "completion_tokens": 40, "ms": 5})
    ctx.put("producer_profile", "main", ctx.project.company)
    ctx.put("product_intel", "p1", ProductIntelligence(
        product_name=ctx.project.company.products[0].name, key_attributes=["raw"], differentiators=["origin"],
        japan_positioning="Gift-grade honey", target_channels=["importer"], readiness_score=62,
        readiness_gaps=["JAS labelling"], regulatory_flags=[], assumptions=[]))
    ctx._put("regulatory", "p1", {"broken": True})  # invalid shape → left out of the workspace, never a 500
    ctx.put("candidates", "main", CandidateList(candidates=list(CANDS.values()), source="mock"))
    return HandlerResult(detail="intake ok", new_tasks=[
        TaskSpec(key="dossier:pr_a", kind="dossier", deps=["intake"], params={"id": "pr_a"}),
        TaskSpec(key="dossier:pr_c", kind="dossier", deps=["intake"], params={"id": "pr_c"}),
        TaskSpec(key="match:all", kind="match", deps=["dossier:pr_a"]),
        TaskSpec(key="proposal:pr_a", kind="proposal", deps=["match:all"]),
        TaskSpec(key="report", kind="report", deps=["proposal:pr_a"]),
    ])


def dossier(ctx: TaskContext, task: Task) -> HandlerResult:
    c = CANDS[task.params["id"]]
    ctx.put("dossier", c.id, ProspectDossier(prospect=c, summary="Illustrative", business_activities=[],
                                             portfolio_signals=[], evidence=[], unknowns=["Everything"]))
    return HandlerResult(detail="dossier ok")


def match(ctx: TaskContext, task: Task) -> HandlerResult:
    ctx.put("match", "pr_a", _match(CANDS["pr_a"], 60, "review"))
    ctx.put("match", "pr_b", _match(CANDS["pr_b"], 64, "review"))
    ctx.put("match", "pr_d", _match(CANDS["pr_d"], 70, "medium"))
    return HandlerResult(detail="3 matches")


def proposal(ctx: TaskContext, task: Task) -> HandlerResult:
    c = CANDS["pr_a"]
    ctx.put("proposal", c.id, Proposal(prospect_id=c.id, prospect_name=c.name, subject_ja="蜂蜜のご紹介",
                                       body_ja=PLACEHOLDER_BODY, back_translation_en="…", cultural_notes=[],
                                       placeholders_to_fill=["担当者名"]))
    return HandlerResult(detail="1 proposal")


def report(ctx: TaskContext, task: Task) -> HandlerResult:
    ctx.put("report", "main", Report(markdown="# Japan-Ready report\n\nIllustrative."))
    return HandlerResult(detail="report ok")


HANDLERS = {"intake": intake, "dossier": dossier, "match": match, "proposal": proposal, "report": report}


# =============================================================================
# Fixture
# =============================================================================
@pytest.fixture
def make_client(tmp_path) -> Iterator[Callable[..., tuple[TestClient, LocalStore]]]:
    from apps.api import main
    original = main.settings

    def factory(**overrides: Any) -> tuple[TestClient, LocalStore]:
        opts: dict[str, Any] = {"jra_mode": "mock", "search_provider": "none", "client_executes": True, "api_key": "",
                                "max_runs_per_hour": 0, "storage_backend": "local",
                                "local_store_path": str(tmp_path / "api.json")}
        opts.update(overrides)
        settings = Settings(**opts)
        store = LocalStore(tmp_path / "api_v2.json")
        engine = Engine(store, settings, dict(HANDLERS), NAMES, planner, lambda p, j: (FakeLLM(), None, None))
        main.configure(settings_=settings, store=store, engine=engine)
        return TestClient(main.app), store

    yield factory
    main.configure(settings_=original, engine=None)
    main._store = None


def _project(client: TestClient, **headers: str) -> dict:
    r = client.post("/projects", json={"website_url": "carpathia-foods.ro", "company": {
        "name": "Test Producer (illustrative)", "description": "Illustrative producer", "is_illustrative": True,
        "products": [{"name": "Acacia Honey 250 g", "description": "Raw honey", "category": "honey"}]}},
        headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _run_job(client: TestClient) -> str:
    project = _project(client)
    r = client.post(f"/projects/{project['id']}/jobs")
    assert r.status_code == 200 and r.json()["status"] == "queued"
    job_id = r.json()["id"]
    for _ in range(20):
        job = client.post(f"/jobs/{job_id}/tick", params={"budget": 5}).json()
        if job["status"] in ("completed", "failed"):
            break
    assert job["status"] == "completed", job
    return job_id


# =============================================================================
# Tests
# =============================================================================
def test_health(make_client):
    client, _ = make_client()
    body = client.get("/health").json()
    assert body == {"status": "ok", "mode": "mock", "storage": "local", "model": body["model"],
                    "client_executes": True, "live_ready": False, "version": "2"}


def test_create_project_validation(make_client):
    client, _ = make_client()
    assert client.post("/projects", json={}).status_code == 400
    assert client.post("/projects", json={"website_url": "   "}).status_code == 400
    assert client.post("/projects", json={"website_url": "not a url"}).status_code == 400
    assert client.post("/projects", json={"website_url": "ftp://example.ro"}).status_code == 400
    assert client.post("/projects", json={"company": {"name": "x", "description": "y", "products": []}}).status_code == 422
    r = client.post("/projects", json={"website_url": "example.ro", "settings": {"top_proposals": 2}})
    assert r.status_code == 200
    assert r.json()["website_url"] == "https://example.ro" and r.json()["settings"]["top_proposals"] == 2
    p = _project(client)
    assert p["company"]["products"][0]["name"] == "Acacia Honey 250 g"
    priced = client.post("/projects", json={"company": {
        "name": "Test Producer", "description": "Illustrative producer",
        "products": [{"name": "Acacia Honey 250 g", "description": "Raw honey", "category": "honey",
                      "exw_price_eur": 7.5}]}})
    assert priced.status_code == 200 and priced.json()["company"]["products"][0]["exw_price_eur"] == 7.5
    bad_price = client.post("/projects", json={"company": {
        "name": "Test Producer", "description": "Illustrative producer",
        "products": [{"name": "Acacia Honey 250 g", "description": "Raw honey", "category": "honey",
                      "exw_price_eur": 0}]}})
    assert bad_price.status_code == 422
    assert client.get(f"/projects/{p['id']}").json()["id"] == p["id"]
    assert {x["id"] for x in client.get("/projects").json()} >= {p["id"], r.json()["id"]}
    assert client.get("/projects/prj_missing").status_code == 404
    assert client.post("/projects/prj_missing/jobs").status_code == 404


def test_job_tick_loop_and_workspace_shape(make_client):
    client, _ = make_client()
    job_id = _run_job(client)
    assert client.get(f"/jobs/{job_id}").json()["progress"]["done"] == 6

    ws = client.get(f"/jobs/{job_id}/workspace", params={"events": 5}).json()
    assert ws["job"]["id"] == job_id and ws["project"]["job_ids"] == [job_id]
    assert ws["company"]["name"] == "Test Producer (illustrative)"
    assert [(t["key"], t["agent"], t["status"]) for t in ws["tasks"]][:2] == [
        ("intake", "Intake Agent", "done"), ("dossier:pr_a", "Buyer Intelligence", "done")]
    assert len(ws["events"]) == 5 and ws["events"][-1]["message"].startswith("Job completed")
    assert [p["key"] for p in ws["products"]] == ["p1"]
    assert ws["products"][0]["intel"]["readiness_score"] == 62 and ws["products"][0]["pricing"] is None
    assert ws["products"][0]["regulatory"] is None

    order = [(p["candidate"]["id"], p["stage"], p["adjusted_score"]) for p in ws["prospects"]]
    assert order == [("pr_d", "qualified", 70.0), ("pr_b", "discovered", 64.0), ("pr_a", "proposal_drafted", 60.0),
                     ("pr_c", "researched", None)]
    assert ws["telemetry_summary"] == {"calls": 1, "live_calls": 1, "prompt_tokens": 100, "completion_tokens": 40,
                                       "models": ["accounts/test/models/m1"]}
    assert ws["qa"] is None and ws["next_actions"] == [] and ws["shortlist"] is None

    events = client.get(f"/jobs/{job_id}/events", params={"after": 0}).json()
    assert events and [e["seq"] for e in events] == sorted(e["seq"] for e in events)
    later = client.get(f"/jobs/{job_id}/events", params={"after": events[-2]["seq"]}).json()
    assert len(later) == 1

    md = client.get(f"/jobs/{job_id}/report.md")
    assert md.status_code == 200 and md.text.startswith("# Japan-Ready report")
    assert md.headers["content-type"].startswith("text/markdown")
    for path in ("/jobs/job_missing", "/jobs/job_missing/workspace", "/jobs/job_missing/events",
                 "/jobs/job_missing/report.md"):
        assert client.get(path).status_code == 404
    assert client.post("/jobs/job_missing/tick").status_code == 404


def test_report_not_ready_is_404(make_client):
    client, _ = make_client()
    project = _project(client)
    job_id = client.post(f"/projects/{project['id']}/jobs").json()["id"]
    assert client.get(f"/jobs/{job_id}/report.md").status_code == 404
    ws = client.get(f"/jobs/{job_id}/workspace").json()
    assert ws["job"]["status"] == "queued" and ws["prospects"] == [] and ws["products"][0]["intel"] is None


def test_approval_rules_and_learning_loop(make_client):
    client, _ = make_client()
    job_id = _run_job(client)
    base = f"/jobs/{job_id}/proposals/pr_a"

    r = client.post(f"{base}/response", json={"outcome": "positive", "notes": "too early"})
    assert r.status_code == 422 and "Approve" in r.json()["detail"]

    r = client.post(f"{base}/approve", json={"approved_by": "Founder"})
    assert r.status_code == 422 and "要確認" in r.json()["detail"]
    r = client.post(f"{base}/approve", json={"approved_by": "Founder", "body_ja": RELATIONSHIP_BODY})
    assert r.status_code == 422 and "relationship" in r.json()["detail"]
    assert client.post(f"{base}/approve", json={"approved_by": ""}).status_code == 422
    assert client.post(f"/jobs/{job_id}/proposals/pr_zzz/approve", json={"approved_by": "F"}).status_code == 404
    assert client.post("/jobs/job_missing/proposals/pr_a/approve", json={"approved_by": "F"}).status_code == 404

    r = client.post(f"{base}/approve", json={"approved_by": "Founder", "body_ja": CLEAN_BODY})
    assert r.status_code == 200, r.text
    approved = r.json()
    assert approved["status"] == "approved" and approved["placeholders_to_fill"] == []
    assert approved["body_ja"] == CLEAN_BODY and approved["requires_human_review"] is True
    assert client.post(f"{base}/approve", json={"approved_by": "Founder"}).status_code == 422  # already approved

    r = client.post(f"{base}/response", json={"outcome": "positive", "notes": "Asked for samples"})
    assert r.status_code == 200 and r.json()["proposal_id"] == approved["id"]
    assert client.post(f"{base}/response", json={"outcome": "maybe"}).status_code == 422

    ws = client.get(f"/jobs/{job_id}/workspace").json()
    top = ws["prospects"][0]
    assert top["candidate"]["id"] == "pr_a" and top["stage"] == "replied" and top["adjusted_score"] == 75.0
    assert [x["outcome"] for x in top["responses"]] == ["positive"]
    assert any("approved by Founder" in e["message"] and "never sends" in e["message"] for e in ws["events"])


def test_api_key_required_for_writes(make_client):
    client, _ = make_client(api_key="s3cret")
    assert client.post("/projects", json={"website_url": "example.ro"}).status_code == 401
    assert client.post("/projects", json={"website_url": "example.ro"},
                       headers={"X-API-Key": "wrong"}).status_code == 401
    project = _project(client, **{"X-API-Key": "s3cret"})
    assert client.post(f"/projects/{project['id']}/jobs").status_code == 401
    assert client.post("/demo").status_code == 401
    assert client.get("/health").status_code == 200 and client.get("/projects").status_code == 200


def test_run_budget_limits_job_creation(make_client):
    client, _ = make_client(max_runs_per_hour=1)
    project = _project(client)
    assert client.post(f"/projects/{project['id']}/jobs").status_code == 200
    r = client.post(f"/projects/{project['id']}/jobs")
    assert r.status_code == 429 and "per hour" in r.json()["detail"]
    assert client.post("/demo").status_code == 429


def test_background_mode_runs_job_without_ticks(make_client):
    client, _ = make_client(client_executes=False)
    project = _project(client)
    job_id = client.post(f"/projects/{project['id']}/jobs").json()["id"]
    deadline = time.monotonic() + 5
    status = "queued"
    while time.monotonic() < deadline and status not in ("completed", "failed"):
        time.sleep(0.05)
        status = client.get(f"/jobs/{job_id}").json()["status"]
    assert status == "completed"


def test_demo_runs_synchronously_in_mock_mode(make_client):
    client, store = make_client()
    r = client.post("/demo")
    assert r.status_code == 200 and r.json()["status"] == "completed"
    project = store.get_project(r.json()["project_id"])
    assert project.company.is_illustrative and project.job_ids == [r.json()["id"]]


def test_copilot_and_pricing_delegate_lazily(make_client, monkeypatch):
    client, _ = make_client()
    job_id = _run_job(client)
    seen: dict[str, Any] = {}

    def answer(store, settings, jid, question):
        seen.update(job=jid, question=question)
        return CopilotAnswer(question=question, answer="Illustrative only.", citations=[], grounded=False, mode="mock")

    monkeypatch.setitem(sys.modules, "agents.copilot", types.SimpleNamespace(answer=answer))
    r = client.post(f"/jobs/{job_id}/copilot", json={"question": "Who should I call first?"})
    assert r.status_code == 200 and r.json()["grounded"] is False and seen["job"] == job_id
    assert client.post(f"/jobs/{job_id}/copilot", json={"question": "x"}).status_code == 422
    assert client.post("/jobs/job_missing/copilot", json={"question": "hello"}).status_code == 404

    def calculate(inp: LandedCostInput, product_name: str) -> LandedCostScenario:
        jpy = inp.exw_price_eur * inp.fx_eur_jpy
        return LandedCostScenario(product_name=product_name, input=inp, lines=[], landed_cost_jpy=jpy,
                                  importer_price_jpy=jpy, wholesale_price_jpy=jpy, shelf_price_jpy=jpy,
                                  shelf_price_multiple=1.0, assumptions=["test"])

    monkeypatch.setitem(sys.modules, "core.pricing", types.SimpleNamespace(calculate=calculate))
    r = client.post("/pricing/calculate", params={"product_name": "Honey"}, json={"exw_price_eur": 7, "fx_eur_jpy": 160})
    assert r.status_code == 200 and r.json()["landed_cost_jpy"] == 1120 and r.json()["product_name"] == "Honey"
    assert client.post("/pricing/calculate", json={"exw_price_eur": 0}).status_code == 422

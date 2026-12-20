"""End-to-end: the full workflow in mock mode, and the API contract around it."""
import importlib

import pytest
from fastapi.testclient import TestClient

from agents.base import AgentContext
from agents.orchestrator import Orchestrator
from core.demo import DEMO_COMPANY
from core.schemas import Project


def test_full_workflow_completes_in_mock_mode(mock_settings):
    run = Orchestrator(AgentContext(settings=mock_settings)).run(Project(company=DEMO_COMPANY))
    assert run.status == "completed", run.error
    assert [s.agent for s in run.steps] == [
        "product_analyst", "market_researcher", "buyer_discovery", "buyer_intelligence",
        "matchmaking", "localization", "quality_assurance"]
    assert len(run.proposals) == 3
    assert run.matches == sorted(run.matches, key=lambda m: m.score, reverse=True)
    # Honesty guarantees in mock mode:
    assert all(c.is_illustrative for c in run.candidates)
    assert all(p.requires_human_review for p in run.proposals)
    assert all(o.label.startswith("AI-simulated") for p in run.proposals for o in p.simulated_objections)
    assert run.qa.overall in {"pass_with_flags", "pass"}
    assert any("illustrative" in a.action.lower() for a in run.next_actions)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("JRA_MODE", "mock")
    monkeypatch.setenv("LOCAL_STORE_PATH", str(tmp_path / "api_store.json"))
    monkeypatch.setenv("API_KEY", "")
    from core import config
    config.get_settings.cache_clear()
    import apps.api.main as main
    importlib.reload(main)
    return TestClient(main.app)


def test_api_demo_approve_and_learning_loop(client):
    assert client.get("/health").json()["mode"] == "mock"
    run = client.post("/demo").json()
    assert run["status"] == "completed"

    proposal = run["proposals"][0]
    # Approval is refused while 【要確認】 placeholders remain.
    r = client.post(f"/proposals/{proposal['id']}/approve", json={"approved_by": "founder"})
    assert r.status_code == 422

    filled = proposal["body_ja"]
    for ph in proposal["placeholders_to_fill"]:
        filled = filled.replace(f"【要確認：{ph}】", "確認済みの内容")
    r = client.post(f"/proposals/{proposal['id']}/approve", json={"approved_by": "founder", "body_ja": filled})
    assert r.status_code == 200 and r.json()["status"] == "approved"

    before = {x["prospect_id"]: x["adjusted_score"] for x in client.get(f"/runs/{run['id']}/ranking").json()}
    r = client.post(f"/proposals/{proposal['id']}/response", json={"outcome": "negative", "notes": "no budget"})
    assert r.status_code == 200
    after = {x["prospect_id"]: x["adjusted_score"] for x in client.get(f"/runs/{run['id']}/ranking").json()}
    assert after[proposal["prospect_id"]] < before[proposal["prospect_id"]]

    report = client.get(f"/runs/{run['id']}/report.md").text
    assert "ILLUSTRATIVE DEMO REPORT" in report and "## 3. Ranked prospects" in report


def test_response_on_unapproved_draft_is_rejected(client):
    run = client.post("/demo").json()
    pid = run["proposals"][1]["id"]
    assert client.post(f"/proposals/{pid}/response", json={"outcome": "positive"}).status_code == 422

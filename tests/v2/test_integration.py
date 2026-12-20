"""Integration: the REAL agents (Team B) running on the REAL engine, store and API (Team A)."""
import re

import pytest
from fastapi.testclient import TestClient

import apps.api.main as main
from core.config import Settings
from core.store import LocalStore

GOOD = ("拝啓　時下ますますご清栄のこととお慶び申し上げます。弊社の商品をご紹介させていただきたく、"
        "ご連絡いたしました。何卒よろしくお願い申し上げます。敬具")


def client_for(tmp_path, **overrides) -> TestClient:
    s = Settings(jra_mode="mock", search_provider="none", local_store_path=str(tmp_path / "s.json"),
                 api_key="", max_runs_per_hour=100, **overrides)
    main.configure(settings_=s, store=LocalStore(str(tmp_path / "s.json")))
    return TestClient(main.app)


@pytest.fixture
def client(tmp_path):
    c = client_for(tmp_path)
    yield c
    main.configure(settings_=Settings(), store=None)


def finished_workspace(client):
    job = client.post("/demo").json()
    assert job["status"] == "completed", job
    return job, client.get(f"/jobs/{job['id']}/workspace").json()


def test_demo_job_produces_the_full_workspace(client):
    job, ws = finished_workspace(client)
    assert ws["job"]["progress"]["failed"] == 0
    kinds = {t["kind"] for t in ws["tasks"]}
    assert {"intake", "product", "regulatory", "market", "pricing", "specsheet", "discovery", "dossier",
            "match", "shortlist", "proposal", "followup", "qa", "report"} <= kinds
    p1 = ws["products"][0]
    assert p1["intel"] and p1["regulatory"]["items"] and p1["pricing"]["shelf_price_jpy"] > 0 and p1["specsheet"]
    assert len(ws["prospects"]) >= 3 and ws["shortlist"]["prospect_ids"]
    assert sum(1 for p in ws["prospects"] if p["proposal"]) == len(ws["shortlist"]["prospect_ids"])
    assert ws["followup"]["steps"] and ws["qa"] and ws["next_actions"]
    assert all(c["candidate"]["is_illustrative"] for c in ws["prospects"])          # mock stays labelled
    assert all(i["official_source_url"].startswith("https://") for i in p1["regulatory"]["items"])
    assert any(e["agent"] for e in ws["events"])
    assert "## " in client.get(f"/jobs/{job['id']}/report.md").text


def test_human_approval_rules_and_learning_loop(client):
    job, ws = finished_workspace(client)
    prospect = next(p for p in ws["prospects"] if p["proposal"])
    pid, proposal = prospect["candidate"]["id"], prospect["proposal"]
    url = f"/jobs/{job['id']}/proposals/{pid}"
    assert client.post(f"{url}/response", json={"outcome": "positive"}).status_code == 422   # not approved yet
    assert client.post(f"{url}/approve", json={"approved_by": "founder"}).status_code == 422  # placeholders left
    bad = client.post(f"{url}/approve", json={"approved_by": "founder", "body_ja": "先日はお世話になりました。" + GOOD})
    assert bad.status_code == 422 and "relationship" in bad.json()["detail"]
    body = re.sub(r"【要確認[:：][^】]+】", "確認済み", proposal["body_ja"])
    assert client.post(f"{url}/approve", json={"approved_by": "founder", "body_ja": body}).status_code == 200
    before = prospect["adjusted_score"]
    assert client.post(f"{url}/response", json={"outcome": "negative", "notes": "no budget"}).status_code == 200
    after = next(p for p in client.get(f"/jobs/{job['id']}/workspace").json()["prospects"]
                 if p["candidate"]["id"] == pid)
    assert after["adjusted_score"] < before and after["stage"] == "declined"


def test_serverless_tick_driver(tmp_path):
    c = client_for(tmp_path, client_executes=True)
    try:
        assert c.get("/health").json()["client_executes"] is True
        project = c.post("/projects", json={"company": main.DEMO_COMPANY.model_dump(mode="json")}).json()
        job = c.post(f"/projects/{project['id']}/jobs").json()
        for _ in range(20):
            if job["status"] in ("completed", "failed"):
                break
            job = c.post(f"/jobs/{job['id']}/tick?budget=5").json()
        assert job["status"] == "completed"
    finally:
        main.configure(settings_=Settings(), store=None)


def test_copilot_and_pricing(client):
    job, _ = finished_workspace(client)
    ans = client.post(f"/jobs/{job['id']}/copilot", json={"question": "What is the estimated shelf price in Japan?"}).json()
    assert ans["grounded"] and ans["citations"] and ans["mode"] == "mock"
    none = client.post(f"/jobs/{job['id']}/copilot", json={"question": "Who won the 1998 football world cup?"}).json()
    assert none["grounded"] is False
    ok = client.post("/pricing/calculate?product_name=Honey", json={"exw_price_eur": 6.5}).json()
    assert ok["shelf_price_jpy"] > ok["landed_cost_jpy"] > 0 and ok["is_estimate"]
    assert client.post("/pricing/calculate", json={"exw_price_eur": 6.5, "retail_margin_pct": 99}).status_code == 422

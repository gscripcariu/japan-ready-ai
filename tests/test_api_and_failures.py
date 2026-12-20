"""Security of the API and behaviour when core steps fail."""
import importlib

from fastapi.testclient import TestClient

from agents.base import AgentContext
from agents.orchestrator import Orchestrator
from agents.quality_assurance import QualityAssurance
from core.config import Settings
from core.demo import DEMO_COMPANY
from core.report import render_markdown
from core.schemas import LanguageIssue, Project, Proposal


def make_client(tmp_path, monkeypatch, api_key="", runs_per_hour="30"):
    monkeypatch.setenv("JRA_MODE", "mock")
    monkeypatch.setenv("MAX_RUNS_PER_HOUR", runs_per_hour)
    monkeypatch.setenv("LOCAL_STORE_PATH", str(tmp_path / "sec.json"))
    monkeypatch.setenv("API_KEY", api_key)
    from core import config
    config.get_settings.cache_clear()
    import apps.api.main as main
    importlib.reload(main)
    return TestClient(main.app)


def test_write_endpoints_require_the_api_key_when_configured(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch, api_key="s3cret")
    assert client.post("/demo").status_code == 401
    assert client.post("/demo", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.post("/demo", headers={"X-API-Key": "s3cret"}).status_code == 200
    assert client.get("/health").status_code == 200  # reads stay open


def test_run_budget_caps_paid_runs(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch, runs_per_hour="2")
    assert [client.post("/demo").status_code for _ in range(3)] == [200, 200, 429]


def test_core_step_failure_stops_the_run_with_a_clear_error(monkeypatch):
    def boom(self, company, product):
        raise RuntimeError("model unavailable")
    monkeypatch.setattr("agents.product_analyst.ProductAnalyst.run", boom)
    run = Orchestrator(AgentContext(settings=Settings(jra_mode="mock", search_provider="none"))).run(
        Project(company=DEMO_COMPANY))
    assert run.status == "failed" and "model unavailable" in run.error
    assert run.steps[-1].status == "error" and not run.proposals and run.finished_at


def test_no_prospects_fails_honestly_instead_of_inventing(tmp_path):
    seed = tmp_path / "empty.json"
    seed.write_text('{"prospects": []}', encoding="utf-8")
    s = Settings(jra_mode="live", fireworks_api_key="x", search_provider="seed", seed_prospects_file=str(seed))
    from agents.product_analyst import ProductAnalyst

    class FakeLLM:
        calls: list = []

        def generate(self, *, mock_factory, **kw):  # behave like mock for the non-research steps
            return mock_factory()

    ctx = AgentContext(settings=s, llm=FakeLLM())
    assert ProductAnalyst(ctx).run(DEMO_COMPANY, DEMO_COMPANY.products[0]).readiness_score > 0
    run = Orchestrator(ctx).run(Project(company=DEMO_COMPANY))
    assert run.status == "failed" and "No prospects found" in run.error and not run.candidates


def test_live_report_has_no_demo_banner_but_keeps_evidence_labels():
    run = Orchestrator(AgentContext(settings=Settings(jra_mode="mock", search_provider="none"))).run(
        Project(company=DEMO_COMPANY))
    real = DEMO_COMPANY.model_copy(update={"is_illustrative": False})
    run.mode = "live"
    md = render_markdown(Project(company=real), run)
    assert "ILLUSTRATIVE DEMO REPORT" not in md
    assert "✅ Verified" in md and "❓ Needs verification" in md and "not a probability" in md


def test_japanese_hard_fail_reaches_qa():
    p = Proposal(prospect_id="p", prospect_name="X", subject_ja="件名", body_ja="本文", back_translation_en="",
                 cultural_notes=[], language_issues=[LanguageIssue(code="invented_relationship", level="fail",
                                                                   message="Implies a prior relationship")])
    assert QualityAssurance().run([], [p], None).overall == "fail"

"""All v2 handlers through a DAG executor in mock mode (offline, deterministic)."""
import time

import pytest

from agents.handlers import dossier as dossier_handler
from agents.handlers import intake
from agents.planner import initial_tasks
from agents.registry import AGENT_NAMES, HANDLERS
from core.config import Settings
from core.contracts import (
    ARTIFACT_KINDS,
    CandidateList,
    CompanyProfile,
    FollowUpPlan,
    LandedCostScenario,
    MarketEvidence,
    MatchResult,
    NextActionList,
    ProductInput,
    ProductIntelligence,
    Project,
    ProjectSettings,
    Proposal,
    ProspectDossier,
    QAReport,
    RegulatoryChecklist,
    Report,
    Shortlist,
    SpecSheet,
    Task,
)
from core.demo import DEMO_COMPANY
from core.knowledge import all_urls
from core.schemas import VerificationStatus
from tests.v2.fakes import FakeStore, make_ctx, run_dag

MODELS = {
    "producer_profile": CompanyProfile, "product_intel": ProductIntelligence, "regulatory": RegulatoryChecklist,
    "market": MarketEvidence, "pricing": LandedCostScenario, "specsheet": SpecSheet, "candidates": CandidateList,
    "dossier": ProspectDossier, "match": MatchResult, "shortlist": Shortlist, "proposal": Proposal,
    "followup": FollowUpPlan, "qa": QAReport, "next_actions": NextActionList, "report": Report,
}


@pytest.fixture
def settings():
    return Settings(jra_mode="mock", search_provider="none")


@pytest.fixture
def demo_run(settings):
    started = time.perf_counter()
    run = run_dag(HANDLERS, initial_tasks, Project(company=DEMO_COMPANY), settings)
    run.elapsed = time.perf_counter() - started
    return run


def test_registry_covers_every_kind():
    assert set(HANDLERS) == set(AGENT_NAMES)
    assert AGENT_NAMES["dossier"] == "Buyer Intelligence" and AGENT_NAMES["qa"] == "Evidence Auditor"
    [t] = initial_tasks(Project(company=DEMO_COMPANY))
    assert (t.key, t.kind, t.agent, t.deps) == ("intake", "intake", "Intake Agent", [])


def test_full_mock_job_produces_every_artifact_kind(demo_run):
    assert not demo_run.errors
    assert all(t.status == "done" for t in demo_run.tasks.values())
    assert demo_run.elapsed < 5
    job = demo_run.job.id
    expected = set(ARTIFACT_KINDS) - {"telemetry", "response"}   # engine / human-entered kinds
    assert demo_run.store.kinds(job) == expected
    for a in demo_run.store.list_artifacts(job):
        MODELS[a.kind].model_validate(a.data)                     # every artifact matches its contract


def test_dag_shape_follows_the_contract(demo_run):
    t = demo_run.tasks
    assert t["product:p1"].deps == ["intake"]
    assert t["regulatory:p1"].deps == ["product:p1"]
    assert t["specsheet:p1"].deps == ["product:p1", "regulatory:p1"]
    assert t["discovery"].deps == ["product:p1"]
    pids = [k.split(":")[1] for k in t if k.startswith("dossier:")]
    assert len(pids) == 5
    for pid in pids:
        assert t[f"match:{pid}"].deps == [f"dossier:{pid}", "product:p1"]
    assert t["shortlist"].tolerate_failed_deps and set(t["shortlist"].deps) == {f"match:{p}" for p in pids}
    proposals = [k for k in t if k.startswith("proposal:")]
    assert len(proposals) == 3
    assert all(t[k].deps == ["shortlist", "specsheet:p1"] for k in proposals)
    assert set(t["followup"].deps) == set(proposals)
    assert t["qa"].tolerate_failed_deps
    assert set(t["qa"].deps) == set(t) - {"qa", "report"}
    assert t["report"].deps == ["qa"]
    assert all(task.agent == AGENT_NAMES[task.kind] for task in t.values())


def _get(run, kind, key, model):
    return model.model_validate(run.store.get_artifact(run.job.id, kind, key).data)


def test_artifact_content_is_honest(demo_run):
    reg = _get(demo_run, "regulatory", "p1", RegulatoryChecklist)
    assert reg.category == "Honey & bee products"
    assert {i.official_source_url for i in reg.items} <= all_urls()
    price = _get(demo_run, "pricing", "p1", LandedCostScenario)
    assert price.input.exw_price_eur == 7.0 and price.input.fx_eur_jpy == 160.0
    assert price.input.consumption_tax_pct == 8.0 and price.shelf_price_jpy > price.landed_cost_jpy
    sheet = _get(demo_run, "specsheet", "p1", SpecSheet)
    fields = {f.label_ja: f for f in sheet.fields}
    assert fields["賞味期限"].value == "24 months" and fields["賞味期限"].status == "provided"
    assert fields["内容量"].value == "250 g"
    assert fields["原材料名"].value == "要確認" and fields["原材料名"].status == "to_confirm"
    assert fields["輸入者"].status == "to_confirm"
    assert sheet.product_name_ja.startswith("ルーマニア産")
    cands = _get(demo_run, "candidates", "main", CandidateList)
    assert cands.source == "mock" and all(c.is_illustrative for c in cands.candidates)
    shortlist = _get(demo_run, "shortlist", "main", Shortlist)
    assert len(shortlist.prospect_ids) == 3
    for pid in shortlist.prospect_ids:
        p = _get(demo_run, "proposal", pid, Proposal)
        assert p.status == "draft" and p.requires_human_review
        assert p.simulated_objections and all("simulated" in o.label for o in p.simulated_objections)
        assert any("商品規格書" in n for n in p.cultural_notes)
        assert any("do not send" in n for n in p.cultural_notes)
    plan = _get(demo_run, "followup", "main", FollowUpPlan)
    days = {s.due_in_business_days for s in plan.steps}
    assert 0 in days and any(7 <= d <= 10 for d in days)
    assert all(s.note.startswith("ILLUSTRATIVE") for s in plan.steps)
    qa = _get(demo_run, "qa", "main", QAReport)
    assert qa.overall == "pass_with_flags" and qa.rejected_claims == 0
    actions = _get(demo_run, "next_actions", "main", NextActionList).actions
    assert any("商品規格書" in a.action for a in actions) and any("blocker" in a.action for a in actions)
    md = _get(demo_run, "report", "main", Report).markdown
    assert "ILLUSTRATIVE REPORT" in md
    for section in ("## 1. Company", "## 2. Products", "## 3. Buyers", "## 4. Japanese proposals",
                    "## 5. Follow-up plan", "## 6. Quality assurance", "## 7. Recommended next actions"):
        assert section in md


def test_logs_are_attributed(demo_run):
    assert demo_run.store.events
    assert all(e.agent and e.task_key for e in demo_run.store.events)


def test_multi_product_job_adds_category_specific_rules(settings):
    company = DEMO_COMPANY.model_copy(update={"products": [
        *DEMO_COMPANY.products,
        ProductInput(name="Fetească Neagră 2022", description="Dry red wine", category="wine",
                     price_range_eur="RON 45 per bottle"),
    ]})
    run = run_dag(HANDLERS, initial_tasks, Project(company=company), settings)
    assert not run.errors
    wine = f"p{len(company.products)}"  # the wine is the last product, whatever the demo company holds
    reg = _get(run, "regulatory", wine, RegulatoryChecklist)
    assert reg.category == "Wine & spirits"
    assert any("Liquor Tax" in i.topic for i in reg.items)
    price = _get(run, "pricing", wine, LandedCostScenario)
    assert price.input.consumption_tax_pct == 10.0
    assert price.assumptions[0].startswith("PLACEHOLDER EXW price")     # RON price is never converted silently
    qa = _get(run, "qa", "main", QAReport)
    assert any(c.target.startswith("Pricing") and c.result == "flag" for c in qa.checks)
    actions = _get(run, "next_actions", "main", NextActionList).actions
    assert any("real EXW price" in a.action for a in actions)


def test_intake_from_website_only_is_offline_and_illustrative(settings):
    project = Project(website_url="https://www.stupina-carpatica.ro/", settings=ProjectSettings(max_prospects=2,
                                                                                               top_proposals=1))
    run = run_dag(HANDLERS, initial_tasks, project, settings)
    assert not run.errors
    company = _get(run, "producer_profile", "main", CompanyProfile)
    assert company.name == "Stupina Carpatica" and company.is_illustrative
    assert company.website == "https://www.stupina-carpatica.ro/"
    assert _get(run, "regulatory", "p1", RegulatoryChecklist).category == "Processed food (general)"
    assert len([k for k in run.tasks if k.startswith("dossier:")]) == 2
    assert len([k for k in run.tasks if k.startswith("proposal:")]) == 1


def test_intake_merge_given_data_wins():
    given = CompanyProfile(name="Given SRL", description="Given", products=[
        ProductInput(name="Honey", description="d", category="honey")])
    extracted = CompanyProfile(name="Site name", description="Site", website="https://x.ro", products=[
        ProductInput(name="honey", description="dup", category="honey"),
        ProductInput(name="Propolis tincture", description="d", category="honey")])
    merged = intake.merge(given, extracted, "https://x.ro")
    assert merged.name == "Given SRL" and merged.website == "https://x.ro"
    assert [p.name for p in merged.products] == ["Honey", "Propolis tincture"]
    with pytest.raises(RuntimeError):
        intake.merge(None, None, None)


def test_name_from_title_and_domain():
    assert intake.name_from_title("Acasă | Stupina Verde", "https://x.ro") == "Stupina Verde"
    assert intake.name_from_title("", "https://www.miere-de-munte.ro/shop") == "Miere De Munte"


def test_dossier_handler_never_raises(settings, monkeypatch):
    run = run_dag(HANDLERS, initial_tasks, Project(company=DEMO_COMPANY), settings)
    pid = next(k.split(":")[1] for k in run.tasks if k.startswith("dossier:"))

    def boom(self, prospect, intel):
        raise TimeoutError("site timed out")
    monkeypatch.setattr(dossier_handler.BuyerIntelligence, "run", boom)
    ctx = make_ctx(run.store, settings, Project(company=DEMO_COMPANY), run.job, agent="Buyer Intelligence")
    task = Task(job_id=run.job.id, key=f"dossier:{pid}", kind="dossier", params={"prospect_id": pid})
    result = HANDLERS["dossier"](ctx, task)
    assert "unreachable" in result.detail
    d = _get(run, "dossier", pid, ProspectDossier)
    assert all(e.status == VerificationStatus.UNKNOWN for e in d.evidence)
    assert "site timed out" in d.summary


def test_shortlist_without_matches_still_plans_audit_and_report(settings):
    store = FakeStore()
    project = Project(company=DEMO_COMPANY)
    run = run_dag({**HANDLERS, "discovery": _empty_discovery}, initial_tasks, project, settings, store=store)
    assert not run.errors
    assert _get(run, "shortlist", "main", Shortlist).prospect_ids == []
    assert run.tasks["followup"].status == "done" and run.tasks["report"].status == "done"
    assert _get(run, "followup", "main", FollowUpPlan).steps == []


def _empty_discovery(ctx, task):
    from agents.handlers.discovery import prospect_tasks
    from core.contracts import HandlerResult
    ctx.put("candidates", "main", CandidateList(candidates=[], source="none"))
    return HandlerResult(detail="0 candidates", new_tasks=prospect_tasks([]))


def test_failed_proposal_does_not_cancel_audit(settings):
    def broken_proposal(ctx, task):
        raise RuntimeError("model down")
    run = run_dag({**HANDLERS, "proposal": broken_proposal}, initial_tasks, Project(company=DEMO_COMPANY), settings)
    assert all(run.tasks[k].status == "failed" for k in run.tasks if k.startswith("proposal:"))
    assert run.tasks["followup"].status == "done"
    assert run.tasks["qa"].status == "done" and run.tasks["report"].status == "done"

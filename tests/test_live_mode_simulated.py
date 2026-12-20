"""Live mode, end to end, with the network simulated.

This exercises the REAL live code paths — Fireworks request building and JSON-schema
validation, the seed-list discovery, multi-page website fetching, excerpt verification,
parallel research with failure isolation, QA and telemetry — without spending money or
depending on the internet. Fireworks answers are canned per schema name; websites are
served by an in-memory transport.
"""
import json

import httpx
import pytest

from agents.base import AgentContext
from agents.orchestrator import Orchestrator
from core.config import Settings
from core.schemas import CompanyProfile, ProductInput, Project
from core.schemas import VerificationStatus as V
from integrations.fireworks import LLMClient
from integrations.sources import SourceFetcher

HOME = """<html><head><meta charset="utf-8"><title>サンプル食品株式会社</title></head><body>
<nav><a href="/company/">会社概要</a> <a href="/products">取扱商品</a> <a href="/recruit">採用</a></nav>
<h1>ようこそ</h1><p>私たちは食の楽しさをお届けします。</p></body></html>"""
COMPANY = """<html><head><meta charset="utf-8"><title>会社概要</title></head><body>
<p>当社は欧州各国から高品質なはちみつやチーズを輸入し、全国の百貨店に卸しています。</p></body></html>"""
PRODUCTS = """<html><head><meta charset="utf-8"><title>取扱商品</title></head><body>
<p>ギフト向けの欧州産スペシャルティ食品を取り扱っております。</p></body></html>"""


def web_handler(request: httpx.Request) -> httpx.Response:
    host, path = request.url.host, request.url.path
    if path == "/robots.txt":
        return httpx.Response(404)
    if host == "sample-foods.example.jp":
        pages = {"/": HOME, "/company/": COMPANY, "/products": PRODUCTS}
        if path in pages:
            return httpx.Response(200, html=pages[path])
        return httpx.Response(404)
    if host == "garbled.example.jp":
        return httpx.Response(200, html="<html><body><p>弊社は食品の専門商社です。</p></body></html>")
    return httpx.Response(500, text="server error")  # broken.example.jp


CANNED = {
    "ProductIntelligence": {
        "product_name": "Raw Acacia Honey 250 g", "key_attributes": ["raw", "acacia"],
        "differentiators": ["Single origin", "Traceable batches"],
        "japan_positioning": "Premium gift honey from the Carpathians.",
        "target_channels": ["importer", "department store"], "readiness_score": 72,
        "readiness_gaps": ["No Japanese product sheet"],
        "regulatory_flags": [{"topic": "Food Sanitation Act notification", "why_it_matters": "Import notification"}],
        "assumptions": ["Based on the submitted profile."],
    },
    "MarketDraft": {"sector_summary": "Imported honey sells in gift channels.", "channels": ["department stores"],
                    "observations": [{"claim": "Gift seasons drive premium food sales."}], "risks": ["Long lead times"]},
    "DossierDraft": {
        "summary": "Importer of European specialty foods supplying department stores.",
        "business_activities": ["Imports European honey and cheese", "Wholesales to department stores"],
        "portfolio_signals": ["Gift-oriented European specialties"],
        "claims": [
            {"claim": "Imports honey and cheese from Europe",
             "excerpt": "欧州各国から高品質なはちみつやチーズを輸入", "kind": "fact"},
            {"claim": "Handles gift-oriented European specialty foods",
             "excerpt": "ギフト向けの欧州産スペシャルティ食品", "kind": "fact"},
            {"claim": "Has 300 employees", "excerpt": "従業員数は300名です", "kind": "fact"},
            {"claim": "Could be open to a Romanian origin story", "kind": "inference"},
        ],
        "unknowns": ["Accepting new suppliers?"],
    },
    "FactorProposal": {k: {"score": 85, "rationale": "Imports European honey (verified)."} for k in
                       ["product_category_fit", "channel_compatibility", "market_positioning",
                        "distribution_capability", "regional_relevance"]}
                      | {"rationale": "Verified European food importer.", "missing_information": ["Contact person"]},
    "ProposalDraft": {
        "subject_ja": "ルーマニア産はちみつのご紹介",
        "body_ja": "【要確認：ご担当者名】様\n拝啓　時下ますますご清栄のこととお慶び申し上げます。貴社が欧州各国から"
                   "高品質なはちみつを輸入されていることを拝見し、ご連絡いたしました。敬具",
        "back_translation_en": "Dear [person in charge], ... Sincerely",
        "cultural_notes": ["Keep the first ask modest."],
    },
    "SimulationOutput": {"objections": [{"objection_en": "Unknown origin.", "objection_ja": "馴染みのない産地です。",
                                         "suggested_response_en": "Offer a small test order.",
                                         "label": "AI-simulated — not real buyer feedback"}]},
}


def fireworks_handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    name = body["response_format"]["json_schema"]["name"]
    assert body["model"].startswith("accounts/fireworks/models/")
    user = body["messages"][1]["content"]
    if name == "DossierDraft" and "garbled.example.jp" in user:
        content = "Sorry, I cannot produce JSON today."  # malformed model output for one prospect
    else:
        content = json.dumps(CANNED[name], ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 100, "completion_tokens": 50}})


@pytest.fixture
def live_run(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    seed = tmp_path / "prospects.json"
    seed.write_text(json.dumps({"prospects": [
        {"name": "サンプル食品株式会社", "url": "https://sample-foods.example.jp/", "channel_type": "importer",
         "location": "Tokyo", "why": "Imports European specialty food"},
        {"name": "Broken Trading", "url": "https://broken.example.jp/", "channel_type": "distributor"},
        {"name": "Garbled Foods", "url": "https://garbled.example.jp/", "channel_type": "retailer"},
    ]}), encoding="utf-8")
    settings = Settings(jra_mode="live", fireworks_api_key="test", fireworks_max_retries=0,
                        search_provider="seed", seed_prospects_file=str(seed))
    ctx = AgentContext(settings=settings,
                       llm=LLMClient(settings, transport=httpx.MockTransport(fireworks_handler)),
                       fetcher=SourceFetcher(settings, transport=httpx.MockTransport(web_handler)))
    company = CompanyProfile(name="Test Apiary", description="Raw honey producer", products=[
        ProductInput(name="Raw Acacia Honey 250 g", description="Raw acacia honey", category="honey")])
    return Orchestrator(ctx).run(Project(company=company))


def test_live_run_completes_despite_a_broken_site_and_a_garbled_model_answer(live_run):
    run = live_run
    assert run.status == "completed", run.error
    assert run.mode == "live"
    assert len(run.dossiers) == 3                      # nothing silently dropped
    assert "research failure" in next(s.detail for s in run.steps if s.agent == "buyer_intelligence")
    assert any("manually" in a.action for a in run.next_actions)


def test_live_evidence_is_verified_on_the_exact_subpage(live_run):
    good = next(d for d in live_run.dossiers if d.prospect.website.startswith("https://sample-foods"))
    by_claim = {e.claim: e for e in good.evidence}
    imports = by_claim["Imports honey and cheese from Europe"]
    assert imports.status == V.VERIFIED and imports.source_url.endswith("/company/")
    gifts = by_claim["Handles gift-oriented European specialty foods"]
    assert gifts.status == V.VERIFIED and gifts.source_url.endswith("/products")
    assert by_claim["Has 300 employees"].status == V.UNKNOWN        # quoted, but not on any page
    assert by_claim["Could be open to a Romanian origin story"].status == V.INFERRED


def test_live_failures_are_honest_not_invented(live_run):
    for name in ("Broken Trading", "Garbled Foods"):
        d = next(x for x in live_run.dossiers if x.prospect.name == name)
        assert all(e.status == V.UNKNOWN for e in d.evidence)
        assert not d.business_activities
    assert live_run.qa.rejected_claims == 0
    assert all(c.discovery_source_url for c in live_run.candidates)  # seed URLs are the discovery source


def test_live_ranking_puts_the_verified_prospect_first(live_run):
    top = live_run.matches[0]
    assert top.prospect_name == "サンプル食品株式会社"
    assert top.factors.evidence_quality.score > live_run.matches[-1].factors.evidence_quality.score
    # The model said 85 for everyone; prospects with zero verified facts are capped in code.
    for m in live_run.matches[1:]:
        assert m.factors.product_category_fit.score == 40 and "Capped" in m.factors.product_category_fit.rationale
        assert m.tier == "review"


def test_live_proposals_and_telemetry(live_run):
    assert len(live_run.proposals) == 3
    assert all("ご担当者名" in p.placeholders_to_fill for p in live_run.proposals)
    live_calls = [c for c in live_run.telemetry if c["mode"] == "live"]
    assert live_calls and all(c["prompt_tokens"] == 100 for c in live_calls)
    assert {"product_analyst", "buyer_intelligence", "matchmaking", "localization"} <= {c["agent"] for c in live_calls}

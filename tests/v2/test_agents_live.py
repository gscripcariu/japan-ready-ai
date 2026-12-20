"""Live mode, all handlers, network simulated: Fireworks (routed by JSON-schema name) and websites (MockTransport).

Covers intake from a producer website (products grounded in site text, invented attributes stripped),
regulatory selection constrained to the knowledge base, dossier excerpt verification on sub-pages,
failure isolation for a broken site, and model telemetry.
"""
import json

import httpx
import pytest

from agents.planner import initial_tasks
from agents.registry import HANDLERS
from core.config import Settings
from core.contracts import (
    CompanyProfile,
    LandedCostScenario,
    ProspectDossier,
    QAReport,
    RegulatoryChecklist,
    SpecSheet,
)
from core.contracts import Project as V2Project
from core.knowledge import all_urls
from core.schemas import VerificationStatus as V
from integrations.fireworks import LLMClient
from integrations.search import SeedFileSearch
from integrations.sources import SourceFetcher
from tests.v2.fakes import run_dag

PRODUCER_HOME = """<html><head><meta charset="utf-8"><title>Acasă | Stupina Carpatică</title></head><body>
<nav><a href="/produse">Produse</a> <a href="/despre">Despre noi</a></nav>
<h1>Stupina Carpatică</h1><p>Apicultori din Munții Carpați din 1998.</p></body></html>"""
PRODUCER_PRODUCTS = """<html><head><meta charset="utf-8"><title>Produse</title></head><body>
<h2>Miere de salcâm crudă 250 g</h2><p>Miere de salcâm crudă, nefiltrată, borcan de sticlă 250 g.
Preț: 7 € / borcan. Termen de valabilitate: 24 luni. Certificare HACCP.</p></body></html>"""
BUYER_HOME = """<html><head><meta charset="utf-8"><title>サンプル食品株式会社</title></head><body>
<nav><a href="/company/">会社概要</a></nav><p>ようこそ</p></body></html>"""
BUYER_COMPANY = """<html><head><meta charset="utf-8"><title>会社概要</title></head><body>
<p>当社は欧州各国から高品質なはちみつやチーズを輸入し、全国の百貨店に卸しています。</p></body></html>"""


def web(request: httpx.Request) -> httpx.Response:
    host, path = request.url.host, request.url.path
    if path == "/robots.txt":
        return httpx.Response(404)
    pages = {
        "stupina.example.ro": {"/": PRODUCER_HOME, "/produse": PRODUCER_PRODUCTS},
        "sample-foods.example.jp": {"/": BUYER_HOME, "/company/": BUYER_COMPANY},
    }.get(host)
    if pages is None:
        return httpx.Response(503, text="unavailable")       # broken.example.jp
    return httpx.Response(200, html=pages[path]) if path in pages else httpx.Response(404)


CANNED = {
    "IntakeDraft": {
        "company_name": "Stupina Carpatică", "company_description": "Beekeepers in the Carpathians since 1998.",
        "products": [
            {"name": "Miere de salcâm crudă 250 g", "description": "Raw unfiltered acacia honey", "category": "honey",
             "certifications": ["HACCP", "EU Organic"], "price_range_eur": "7 €", "shelf_life": "24 luni",
             "packaging": "borcan de sticlă 250 g", "evidence_excerpt": "Miere de salcâm crudă, nefiltrată"},
            {"name": "Black Truffle Honey", "description": "Invented", "category": "honey",
             "evidence_excerpt": "truffle honey from Alba"},
        ],
    },
    "ProductIntelligence": {
        "product_name": "Miere de salcâm crudă 250 g", "key_attributes": ["raw", "acacia"],
        "differentiators": ["Single origin"], "japan_positioning": "Premium gift honey from the Carpathians.",
        "target_channels": ["importer"], "readiness_score": 70, "readiness_gaps": ["No Japanese product sheet"],
        "regulatory_flags": [{"topic": "Food Sanitation Act", "why_it_matters": "Notification"}],
        "assumptions": ["From the website."],
    },
    "RegulatorySelection": {"items": [
        {"id": "honey_residues", "applies_because": "Raw honey; residue tests expected.", "priority": "blocker"},
        {"id": "made_up_rule", "applies_because": "Invented by the model", "priority": "blocker"},
    ]},
    "MarketDraft": {"sector_summary": "Imported honey sells in gift channels.", "channels": ["department stores"],
                    "observations": [{"claim": "Gift seasons drive premium food sales."}], "risks": ["Lead times"]},
    "SpecNameDraft": {"product_name_ja": "ルーマニア産 アカシアはちみつ 250g"},
    "DossierDraft": {
        "summary": "Importer of European specialty foods.", "business_activities": ["Imports European honey"],
        "portfolio_signals": ["European specialties"],
        "claims": [
            {"claim": "Imports honey and cheese from Europe", "excerpt": "欧州各国から高品質なはちみつやチーズを輸入",
             "kind": "fact"},
            {"claim": "Has 300 employees", "excerpt": "従業員数は300名です", "kind": "fact"},
            {"claim": "Could like a Romanian origin story", "kind": "inference"},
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
        "back_translation_en": "Dear [person in charge], ... Sincerely", "cultural_notes": ["Keep the ask modest."],
    },
    "SimulationOutput": {"objections": [{"objection_en": "Unknown origin.", "objection_ja": "馴染みのない産地です。",
                                         "suggested_response_en": "Offer a small test order.",
                                         "label": "AI-simulated — not real buyer feedback"}]},
}


def fireworks(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    name = body["response_format"]["json_schema"]["name"]
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(CANNED[name], ensure_ascii=False)}}],
                                     "usage": {"prompt_tokens": 120, "completion_tokens": 40}})


@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    seed = tmp_path / "prospects.json"
    seed.write_text(json.dumps({"prospects": [
        {"name": "サンプル食品株式会社", "url": "https://sample-foods.example.jp/", "channel_type": "importer",
         "location": "Tokyo", "why": "Imports European specialty food"},
        {"name": "Broken Trading", "url": "https://broken.example.jp/", "channel_type": "distributor"},
    ]}), encoding="utf-8")
    settings = Settings(jra_mode="live", fireworks_api_key="test", fireworks_max_retries=0,
                        search_provider="seed", seed_prospects_file=str(seed))
    llm = LLMClient(settings, transport=httpx.MockTransport(fireworks))
    run = run_dag(HANDLERS, initial_tasks, V2Project(website_url="https://stupina.example.ro/"), settings, llm=llm,
                  search=SeedFileSearch(str(seed)), fetcher=SourceFetcher(settings, transport=httpx.MockTransport(web)))
    return run


def _get(run, kind, key, model):
    return model.model_validate(run.store.get_artifact(run.job.id, kind, key).data)


def test_live_job_completes(live):
    assert not live.errors, live.errors
    assert all(t.status == "done" for t in live.tasks.values())
    assert live.job.mode == "live"


def test_intake_grounds_products_in_the_website(live):
    company = _get(live, "producer_profile", "main", CompanyProfile)
    assert company.name == "Stupina Carpatică" and not company.is_illustrative
    assert company.website == "https://stupina.example.ro/"
    [product] = company.products                                  # the invented truffle honey is dropped
    assert product.name == "Miere de salcâm crudă 250 g"
    assert product.certifications == ["HACCP"]                    # "EU Organic" is not on the site
    assert product.price_range_eur == "7 €" and product.shelf_life == "24 luni"
    assert any("not visible on the site" in e.message for e in live.store.events)


def test_regulatory_selection_is_constrained_to_the_kb(live):
    reg = _get(live, "regulatory", "p1", RegulatoryChecklist)
    assert {i.official_source_url for i in reg.items} <= all_urls()
    assert "Invented by the model" not in {i.applies_because for i in reg.items}
    residues = next(i for i in reg.items if "residues in honey" in i.topic)
    assert residues.priority == "blocker" and residues.applies_because.startswith("Raw honey")
    assert any("Food Sanitation Act" in i.topic for i in reg.items)    # core kept though the model omitted it
    assert not any("Organic JAS" in i.topic for i in reg.items)       # organic claim was stripped at intake


def test_pricing_and_specsheet_use_site_data(live):
    price = _get(live, "pricing", "p1", LandedCostScenario)
    assert price.input.exw_price_eur == 7.0
    sheet = _get(live, "specsheet", "p1", SpecSheet)
    assert sheet.product_name_ja == "ルーマニア産 アカシアはちみつ 250g"
    fields = {f.label_ja: f for f in sheet.fields}
    assert fields["認証"].value == "HACCP" and fields["賞味期限"].value == "24 luni"


def test_dossier_verification_and_failure_isolation(live):
    dossiers = [ProspectDossier.model_validate(a.data) for a in live.store.list_artifacts(live.job.id, "dossier")]
    good = next(d for d in dossiers if d.prospect.website.startswith("https://sample-foods"))
    by_claim = {e.claim: e for e in good.evidence}
    assert by_claim["Imports honey and cheese from Europe"].status == V.VERIFIED
    assert by_claim["Imports honey and cheese from Europe"].source_url.endswith("/company/")
    assert by_claim["Has 300 employees"].status == V.UNKNOWN
    assert by_claim["Could like a Romanian origin story"].status == V.INFERRED
    broken = next(d for d in dossiers if d.prospect.name == "Broken Trading")
    assert all(e.status == V.UNKNOWN for e in broken.evidence) and not broken.business_activities
    qa = _get(live, "qa", "main", QAReport)
    assert qa.overall != "fail" and qa.rejected_claims == 0


def test_live_telemetry_covers_v2_agents(live):
    agents = {c["agent"] for c in live.llm.calls if c["mode"] == "live"}
    assert {"intake", "regulatory", "specsheet", "product_analyst", "buyer_intelligence", "localization"} <= agents
    assert all(c["prompt_tokens"] == 120 for c in live.llm.calls)


def test_unreadable_website_without_products_fails_honestly(tmp_path):
    settings = Settings(jra_mode="live", fireworks_api_key="test", search_provider="none")
    run = run_dag(HANDLERS, initial_tasks, V2Project(website_url="https://broken.example.jp/"), settings,
                  llm=LLMClient(settings, transport=httpx.MockTransport(fireworks)),
                  fetcher=SourceFetcher(settings, transport=httpx.MockTransport(web)))
    assert run.tasks["intake"].status == "failed"
    assert "Add the products manually" in run.errors["intake"]
    assert run.store.get_artifact(run.job.id, "producer_profile", "main") is None

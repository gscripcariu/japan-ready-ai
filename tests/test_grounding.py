"""The anti-hallucination guarantees. If these fail, the product's core promise is broken."""
from datetime import UTC, datetime

from agents.buyer_discovery import DiscoveryPick, ground_picks
from agents.buyer_intelligence import DossierClaim, grade_claims
from agents.quality_assurance import QualityAssurance
from core.schemas import Evidence, ProspectCandidate, ProspectDossier
from core.schemas import VerificationStatus as V
from integrations.search import SearchResult
from integrations.sources import FetchedPage, verify_excerpt

RESULTS = [
    SearchResult("株式会社サンプル食品", "https://sample-foods.example.jp", "欧州食品の輸入", "tavily"),
    SearchResult("Food News", "https://news.example.com/a", "article", "tavily"),
]


def test_discovery_drops_picks_that_do_not_map_to_real_results():
    picks = [
        DiscoveryPick(result_index=0, company_name="株式会社サンプル食品", channel_type="importer", reason="imports EU food"),
        DiscoveryPick(result_index=7, company_name="Invented Trading Co.", channel_type="importer", reason="made up"),
        DiscoveryPick(result_index=0, company_name="duplicate", channel_type="importer", reason="dup"),
    ]
    out = ground_picks(picks, RESULTS, limit=10)
    assert len(out) == 1
    assert out[0].website == "https://sample-foods.example.jp"
    assert out[0].discovery_source_url == RESULTS[0].url


def test_verify_excerpt_handles_japanese_width_and_whitespace():
    page = "当社は　ヨーロッパ各国から高品質な食品を輸入しています。ＡＢＣ商品"
    assert verify_excerpt("ヨーロッパ各国から高品質な食品を輸入", page)
    assert verify_excerpt("ABC商品 は無いが", page) is False
    assert verify_excerpt("短い", page) is False  # too short to count as evidence


def test_claims_without_matching_excerpt_are_not_verified():
    page = FetchedPage("https://sample-foods.example.jp", "T",
                       "当社はヨーロッパ各国から高品質な食品を輸入しています。", datetime.now(UTC), True)
    graded = grade_claims([
        DossierClaim(claim="Imports European food", excerpt="ヨーロッパ各国から高品質な食品を輸入"),
        DossierClaim(claim="Has 500 employees", excerpt="従業員数は500名です"),
        DossierClaim(claim="Might like Romanian honey", kind="inference"),
    ], page, "test")
    assert [g.status for g in graded] == [V.VERIFIED, V.UNKNOWN, V.INFERRED]


def test_qa_rejects_verified_claims_without_support():
    p = ProspectCandidate(name="X", website="https://x.example.jp", discovery_source_url="https://x.example.jp")
    bad = Evidence(claim="Imports wine", status=V.VERIFIED, produced_by="t")  # no URL, no excerpt
    d = ProspectDossier(prospect=p, summary="", business_activities=[], portfolio_signals=[],
                        evidence=[bad], unknowns=[])
    report = QualityAssurance().run([d], [], None)
    assert bad.status == V.REJECTED
    assert report.overall == "fail" and report.rejected_claims == 1


def test_qa_fails_real_prospect_without_discovery_source():
    p = ProspectCandidate(name="Ghost Co", website="https://ghost.example.jp")
    d = ProspectDossier(prospect=p, summary="", business_activities=[], portfolio_signals=[], evidence=[], unknowns=[])
    assert QualityAssurance().run([d], [], None).overall == "fail"

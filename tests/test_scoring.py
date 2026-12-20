from core.schemas import Evidence, FactorScore, FitFactors
from core.schemas import VerificationStatus as V
from core.scoring import WEIGHTS, adjusted_score, evidence_quality, tier_for, weighted_score


def ev(status, n=1):
    return [Evidence(claim="x", status=status, produced_by="t", source_url="https://a.jp", excerpt="xxxxxxxxxxxxx")
            for _ in range(n)]


def test_weights_sum_to_one():
    assert abs(sum(WEIGHTS.values()) - 1) < 1e-9


def test_weighted_score_formula():
    f = lambda s: FactorScore(score=s, rationale="r")
    factors = FitFactors(product_category_fit=f(100), channel_compatibility=f(80), market_positioning=f(60),
                         distribution_capability=f(40), regional_relevance=f(20), evidence_quality=f(0))
    # 25 + 16 + 12 + 6 + 2 + 0
    assert weighted_score(factors) == 61.0


def test_evidence_quality_rewards_verification_and_caps_thin_evidence():
    assert evidence_quality([]).score == 0
    assert evidence_quality(ev(V.VERIFIED, 5)).score == 100
    assert evidence_quality(ev(V.VERIFIED, 2)).score <= 60          # fewer than 3 verified → capped
    assert evidence_quality(ev(V.UNKNOWN, 5)).score == 10
    assert evidence_quality(ev(V.REJECTED, 3)).score == 0


def test_tiers():
    assert tier_for(80) == "high" and tier_for(79.9) == "medium" and tier_for(64.9) == "review"


def test_learning_loop_adjustment_is_bounded():
    assert adjusted_score(90, ["positive"]) == 100
    assert adjusted_score(70, ["negative"]) == 45
    assert adjusted_score(10, ["negative", "negative"]) == 0

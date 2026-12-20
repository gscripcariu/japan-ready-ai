"""Transparent buyer-fit scoring.

    S = 0.25·P + 0.20·C + 0.20·M + 0.15·D + 0.10·R + 0.10·E

P product-category fit · C channel compatibility · M market positioning ·
D distribution capability · R regional/commercial relevance · E evidence quality.

The LLM may propose P, C, M, D and R with a written rationale. E is ALWAYS
computed here, from the evidence itself, so the model cannot inflate it.
The final score is computed here too — never by the model.
"""
from __future__ import annotations

from core.schemas import Evidence, FactorScore, FitFactors, VerificationStatus

WEIGHTS: dict[str, float] = {
    "product_category_fit": 0.25,
    "channel_compatibility": 0.20,
    "market_positioning": 0.20,
    "distribution_capability": 0.15,
    "regional_relevance": 0.10,
    "evidence_quality": 0.10,
}
assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9

HIGH_THRESHOLD = 80
MEDIUM_THRESHOLD = 65

# Learning-loop adjustments from REAL buyer responses (points added to the final score).
RESPONSE_ADJUSTMENT = {"positive": 15.0, "neutral": 3.0, "no_reply": -5.0, "negative": -25.0}


def evidence_quality(evidence: list[Evidence]) -> FactorScore:
    """Score 0-100 from how much of a dossier is actually verified.

    verified = 1.0 point, inferred = 0.4, unknown = 0.1, rejected = -0.5.
    Few claims are penalised: fewer than 3 verified facts caps the score at 60.
    """
    if not evidence:
        return FactorScore(score=0, rationale="No evidence collected.")
    weights = {
        VerificationStatus.VERIFIED: 1.0,
        VerificationStatus.INFERRED: 0.4,
        VerificationStatus.UNKNOWN: 0.1,
        VerificationStatus.REJECTED: -0.5,
    }
    raw = sum(weights[e.status] for e in evidence) / len(evidence)
    score = max(0, min(100, round(raw * 100)))
    verified = sum(1 for e in evidence if e.status == VerificationStatus.VERIFIED)
    if verified < 3:
        score = min(score, 60)
    return FactorScore(
        score=score,
        rationale=f"{verified} of {len(evidence)} claims verified against public sources.",
    )


def weighted_score(factors: FitFactors) -> float:
    total = 0.0
    for name, weight in WEIGHTS.items():
        total += weight * getattr(factors, name).score
    return round(total, 1)


def tier_for(score: float) -> str:
    if score >= HIGH_THRESHOLD:
        return "high"
    if score >= MEDIUM_THRESHOLD:
        return "medium"
    return "review"


def adjusted_score(score: float, outcomes: list[str]) -> float:
    """Apply the learning loop: real buyer outcomes move a prospect up or down."""
    adj = sum(RESPONSE_ADJUSTMENT.get(o, 0.0) for o in outcomes)
    return round(max(0.0, min(100.0, score + adj)), 1)

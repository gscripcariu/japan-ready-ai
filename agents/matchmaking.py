"""Matchmaking — explainable buyer-product fit.

The model proposes five factor scores WITH rationales. Evidence quality and the
final weighted score are computed in code (core/scoring.py).
"""
from __future__ import annotations

from pydantic import BaseModel

from agents.base import HOUSE_RULES, Agent
from core.schemas import FactorScore, FitFactors, MatchResult, ProductIntelligence, ProspectDossier, VerificationStatus
from core.scoring import evidence_quality, tier_for, weighted_score

SYSTEM = HOUSE_RULES + """
Role: Matchmaking analyst. Score how well one Japanese prospect fits one product,
using ONLY the dossier provided. Give each factor 0-100 with a one-sentence
rationale that cites dossier facts. Be conservative: missing information lowers
a score, it never raises it. Factors:
- product_category_fit: does the prospect handle this kind of product?
- channel_compatibility: does its channel suit a premium imported specialty?
- market_positioning: does its positioning (premium, gift, mass) match?
- distribution_capability: can it import, store and distribute in Japan?
- regional_relevance: geographic or commercial relevance (EU/Eastern Europe links)."""


class FactorProposal(BaseModel):
    product_category_fit: FactorScore
    channel_compatibility: FactorScore
    market_positioning: FactorScore
    distribution_capability: FactorScore
    regional_relevance: FactorScore
    rationale: str
    missing_information: list[str]


_MOCK_BASE = {  # channel_type -> (P, C, M, D, R)
    "importer": (92, 90, 88, 90, 75),
    "distributor": (86, 84, 82, 85, 65),
    "department_store": (80, 82, 90, 60, 55),
    "e_commerce": (75, 72, 78, 55, 50),
    "food_service": (60, 55, 62, 70, 45),
}


class Matchmaking(Agent):
    name = "matchmaking"

    def run(self, intel: ProductIntelligence, dossier: ProspectDossier) -> MatchResult:
        proposal = self.ctx.llm.generate(
            agent=self.name, system=SYSTEM,
            user=f"PRODUCT:\n{intel.model_dump_json()}\n\nDOSSIER:\n{dossier.model_dump_json()}",
            output_model=FactorProposal, mock_factory=lambda: self._mock(dossier),
        )
        return assemble_match(dossier, proposal)

    def _mock(self, d: ProspectDossier) -> FactorProposal:
        p, c, m, dist, r = _MOCK_BASE.get(d.prospect.channel_type, (55, 55, 55, 55, 40))
        verified = [e.claim for e in d.evidence if e.status == VerificationStatus.VERIFIED]
        why = f"Based on {len(verified)} verified fact(s): " + ("; ".join(verified[:2]) or "none")
        return FactorProposal(
            product_category_fit=FactorScore(score=p, rationale=why),
            channel_compatibility=FactorScore(score=c, rationale=f"Channel: {d.prospect.channel_type}."),
            market_positioning=FactorScore(score=m, rationale="Premium/gift positioning signals in the dossier."),
            distribution_capability=FactorScore(score=dist, rationale="Import and distribution role as stated."),
            regional_relevance=FactorScore(score=r, rationale="No direct Romanian link found; EU sourcing signals."),
            rationale=f"Channel: {d.prospect.channel_type.replace('_', ' ')} in {d.prospect.location} — illustrative scoring.",
            missing_information=list(d.unknowns),
        )


UNVERIFIED_CAP = 40  # without a single verified fact, no factor may exceed this


def _cap(f: FactorScore, cap: int) -> FactorScore:
    if f.score <= cap:
        return f
    return FactorScore(score=cap, rationale=f"{f.rationale} [Capped at {cap}: no verified facts about this prospect.]")


def assemble_match(dossier: ProspectDossier, proposal: FactorProposal) -> MatchResult:
    verified = sum(1 for e in dossier.evidence if e.status == VerificationStatus.VERIFIED)
    cap = 100 if verified else UNVERIFIED_CAP  # "missing information lowers a score, it never raises it" — in code
    factors = FitFactors(
        product_category_fit=_cap(proposal.product_category_fit, cap),
        channel_compatibility=_cap(proposal.channel_compatibility, cap),
        market_positioning=_cap(proposal.market_positioning, cap),
        distribution_capability=_cap(proposal.distribution_capability, cap),
        regional_relevance=_cap(proposal.regional_relevance, cap),
        evidence_quality=evidence_quality(dossier.evidence),
    )
    score = weighted_score(factors)
    return MatchResult(
        prospect_id=dossier.prospect.id, prospect_name=dossier.prospect.name, factors=factors,
        score=score, tier=tier_for(score), rationale=proposal.rationale,
        missing_information=proposal.missing_information,
    )

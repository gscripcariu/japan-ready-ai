"""Domain schemas — the contracts every agent reads and writes.

Rule of the house: every agent returns one of these Pydantic models, validated.
Free text from a model never flows through the system unvalidated.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Evidence — the backbone of the product
# ---------------------------------------------------------------------------
class VerificationStatus(str, Enum):
    VERIFIED = "verified"        # a fetched public source contains the supporting text
    INFERRED = "inferred"        # an AI conclusion drawn from verified facts
    UNKNOWN = "unknown"          # needs human verification before anyone relies on it
    REJECTED = "rejected"        # QA found the claim unsupported or contradicted


class Evidence(BaseModel):
    id: str = Field(default_factory=lambda: new_id("ev"))
    claim: str
    status: VerificationStatus
    source_url: str | None = None
    source_title: str | None = None
    excerpt: str | None = Field(
        default=None, description="Short supporting excerpt (<= 300 chars) copied from the source."
    )
    retrieved_at: datetime | None = None
    produced_by: str = Field(description="Agent that produced the claim.")
    note: str | None = None

    @field_validator("excerpt")
    @classmethod
    def _short_excerpt(cls, v: str | None) -> str | None:
        return v[:300] if v else v


# ---------------------------------------------------------------------------
# Company onboarding
# ---------------------------------------------------------------------------
class ProductInput(BaseModel):
    name: str
    description: str
    category: str = Field(examples=["honey", "cheese", "charcuterie", "wine", "preserves"])
    certifications: list[str] = Field(default_factory=list)
    price_range_eur: str | None = None
    exw_price_eur: float | None = Field(
        default=None, gt=0, description="Optional ex-works price per retail unit, entered by the producer."
    )
    shelf_life: str | None = None
    min_order_quantity: str | None = None
    packaging: str | None = None


class CompanyProfile(BaseModel):
    name: str
    country: str = "Romania"
    sector: str = "Premium food"
    description: str
    website: str | None = None
    export_objectives: str = "Find a first Japanese importer or distributor."
    is_illustrative: bool = Field(
        default=False, description="True for demo/test companies that are not real businesses."
    )
    products: list[ProductInput] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Agent outputs
# ---------------------------------------------------------------------------
class RegulatoryFlag(BaseModel):
    topic: str
    why_it_matters: str
    status: Literal["needs_human_verification"] = "needs_human_verification"


class ProductIntelligence(BaseModel):
    product_name: str
    key_attributes: list[str]
    differentiators: list[str]
    japan_positioning: str = Field(description="One-paragraph proposed positioning for Japan.")
    target_channels: list[str]
    readiness_score: int = Field(ge=0, le=100, description="Internal Japan-readiness estimate.")
    readiness_gaps: list[str]
    regulatory_flags: list[RegulatoryFlag]
    assumptions: list[str]


class MarketEvidence(BaseModel):
    sector_summary: str
    channels: list[str]
    observations: list[Evidence]
    risks: list[str]


ChannelType = Literal[
    "importer", "distributor", "trading_company", "retailer",
    "department_store", "e_commerce", "food_service", "other",
]


class ProspectCandidate(BaseModel):
    id: str = Field(default_factory=lambda: new_id("pr"))
    name: str
    website: str | None = None
    channel_type: ChannelType = "other"
    location: str | None = None
    discovery_source_url: str | None = Field(
        default=None, description="The search result / list where this company was found."
    )
    discovery_reason: str = ""
    is_illustrative: bool = Field(
        default=False, description="True when the prospect is a labelled placeholder, not a real company."
    )


class ProspectDossier(BaseModel):
    prospect: ProspectCandidate
    summary: str
    business_activities: list[str]
    portfolio_signals: list[str]
    evidence: list[Evidence]
    unknowns: list[str] = Field(description="Questions only a human (or the buyer) can answer.")


class FactorScore(BaseModel):
    score: int = Field(ge=0, le=100)
    rationale: str


class FitFactors(BaseModel):
    product_category_fit: FactorScore          # P
    channel_compatibility: FactorScore         # C
    market_positioning: FactorScore            # M
    distribution_capability: FactorScore       # D
    regional_relevance: FactorScore            # R
    evidence_quality: FactorScore              # E (computed in code, never by the LLM)


class MatchResult(BaseModel):
    prospect_id: str
    prospect_name: str
    factors: FitFactors
    score: float = Field(ge=0, le=100)
    tier: Literal["high", "medium", "review"]
    rationale: str
    missing_information: list[str]
    disclaimer: str = "Internal prioritisation score — not a probability that this company will buy."


class SimulatedObjection(BaseModel):
    objection_en: str
    objection_ja: str
    suggested_response_en: str
    label: Literal["AI-simulated — not real buyer feedback"] = "AI-simulated — not real buyer feedback"


class LanguageIssue(BaseModel):
    code: str
    level: Literal["fail", "warn"]
    message: str


class Proposal(BaseModel):
    id: str = Field(default_factory=lambda: new_id("op"))
    prospect_id: str
    prospect_name: str
    subject_ja: str
    body_ja: str
    back_translation_en: str
    cultural_notes: list[str]
    placeholders_to_fill: list[str] = Field(default_factory=list)
    simulated_objections: list[SimulatedObjection] = Field(default_factory=list)
    language_issues: list[LanguageIssue] = Field(default_factory=list,
                                                 description="Deterministic Japanese-letter checks (core/japanese_checks.py).")
    status: Literal["draft", "approved", "sent", "replied", "declined"] = "draft"
    requires_human_review: Literal[True] = True


class QACheck(BaseModel):
    target: str
    result: Literal["pass", "flag", "fail"]
    reason: str


class QAReport(BaseModel):
    checks: list[QACheck]
    verified_claims: int
    inferred_claims: int
    unknown_claims: int
    rejected_claims: int
    overall: Literal["pass", "pass_with_flags", "fail"]


class NextAction(BaseModel):
    priority: int = Field(ge=1, le=5)
    action: str
    owner: Literal["founder", "ai", "buyer"] = "founder"
    related_prospect_id: str | None = None


# ---------------------------------------------------------------------------
# Projects, runs and the learning loop
# ---------------------------------------------------------------------------
class StepLog(BaseModel):
    agent: str
    status: Literal["ok", "skipped", "error"]
    started_at: datetime
    duration_ms: int
    detail: str = ""


class PipelineRun(BaseModel):
    id: str = Field(default_factory=lambda: new_id("run"))
    project_id: str
    mode: Literal["mock", "live"]
    status: Literal["running", "completed", "failed"] = "running"
    created_at: datetime = Field(default_factory=utcnow)
    steps: list[StepLog] = Field(default_factory=list)
    product_intelligence: list[ProductIntelligence] = Field(default_factory=list)
    market_evidence: MarketEvidence | None = None
    candidates: list[ProspectCandidate] = Field(default_factory=list)
    dossiers: list[ProspectDossier] = Field(default_factory=list)
    matches: list[MatchResult] = Field(default_factory=list)
    proposals: list[Proposal] = Field(default_factory=list)
    qa: QAReport | None = None
    next_actions: list[NextAction] = Field(default_factory=list)
    telemetry: list[dict] = Field(default_factory=list, description="One entry per model call (agent, mode, ms, tokens).")
    finished_at: datetime | None = None
    error: str | None = None


class Project(BaseModel):
    id: str = Field(default_factory=lambda: new_id("prj"))
    created_at: datetime = Field(default_factory=utcnow)
    company: CompanyProfile
    run_ids: list[str] = Field(default_factory=list)


class BuyerResponse(BaseModel):
    """A REAL response from a real buyer, entered by a human. Drives the learning loop."""
    proposal_id: str
    outcome: Literal["positive", "neutral", "negative", "no_reply"]
    notes: str = ""
    recorded_at: datetime = Field(default_factory=utcnow)


__all__ = [n for n in dir() if not n.startswith("_")]
_ = HttpUrl  # re-exported for callers that want URL validation

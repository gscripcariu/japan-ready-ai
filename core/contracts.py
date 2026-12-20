"""v2 FROZEN CONTRACTS — the interface every part of Japan-Ready OS codes against.

Three teams build in parallel against this file:
  * engine + store + API   (core/engine.py, core/store.py, apps/api/)
  * intelligence agents    (agents/, core/knowledge/)
  * web app                (apps/web/)
Change it only through the integrator. Existing v1 models in core/schemas.py are reused, not duplicated.

Vocabulary
  Project   one producer (company + products + settings)
  Job       one analysis of a project; a durable DAG of Tasks
  Task      one unit of agent work (e.g. "dossier:pr_ab12"); may create new tasks (dynamic fan-out)
  Artifact  a typed result stored under (job_id, kind, key); the UI reads artifacts, never task internals
  Event     an append-only log line for the live agent console
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from core.schemas import (  # re-exported v1 building blocks
    BuyerResponse,
    CompanyProfile,
    Evidence,
    LanguageIssue,
    MarketEvidence,
    MatchResult,
    NextAction,
    ProductInput,
    ProductIntelligence,
    Proposal,
    ProspectCandidate,
    ProspectDossier,
    QAReport,
    SimulatedObjection,
    VerificationStatus,
    new_id,
    utcnow,
)


# =============================================================================
# Projects
# =============================================================================
class ProjectSettings(BaseModel):
    max_prospects: int = Field(default=12, ge=1, le=40)
    top_proposals: int = Field(default=3, ge=1, le=10)
    fx_eur_jpy: float = Field(default=160.0, gt=0, description="EUR→JPY rate used by pricing; user-editable.")
    target_channels: list[str] = Field(default_factory=list, description="Optional preference, e.g. ['importer'].")
    language: Literal["en", "ro", "ja"] = "en"


class ProjectCreate(BaseModel):
    """POST /projects body. Either give products, or a website_url for the Intake agent to read (or both)."""
    company: CompanyProfile | None = None
    website_url: str | None = None
    settings: ProjectSettings = Field(default_factory=ProjectSettings)


class Project(BaseModel):
    id: str = Field(default_factory=lambda: new_id("prj"))
    created_at: datetime = Field(default_factory=utcnow)
    company: CompanyProfile | None = None  # filled by Intake when only website_url was given
    website_url: str | None = None
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
    job_ids: list[str] = Field(default_factory=list)


# =============================================================================
# Durable task graph
# =============================================================================
TaskStatus = Literal["pending", "running", "done", "failed", "skipped"]
JobStatus = Literal["queued", "running", "completed", "failed"]


class TaskSpec(BaseModel):
    """What a planner or handler asks the engine to create. `key` is unique within a job."""
    key: str = Field(examples=["intake", "product:p1", "dossier:pr_ab12", "qa"])
    kind: str = Field(examples=["intake", "product", "regulatory", "market", "pricing", "specsheet", "discovery",
                                "dossier", "match", "shortlist", "proposal", "simulation", "followup", "qa", "report"])
    deps: list[str] = Field(default_factory=list, description="Task keys that must finish first.")
    params: dict[str, Any] = Field(default_factory=dict)
    tolerate_failed_deps: bool = Field(default=False, description="Run even if a dependency failed/skipped.")
    agent: str = Field(default="", description="Human-readable agent name for the console.")


class Task(TaskSpec):
    job_id: str
    status: TaskStatus = "pending"
    attempts: int = 0
    max_attempts: int = 2
    detail: str = ""
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    claimed_until: datetime | None = None  # lease; an expired lease means the worker died → reclaimable


class JobProgress(BaseModel):
    total: int = 0
    done: int = 0
    failed: int = 0
    running: int = 0
    pending: int = 0


class Job(BaseModel):
    id: str = Field(default_factory=lambda: new_id("job"))
    project_id: str
    mode: Literal["mock", "live"]
    status: JobStatus = "queued"
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    progress: JobProgress = Field(default_factory=JobProgress)
    error: str | None = None


class Event(BaseModel):
    job_id: str
    seq: int = 0  # assigned by the store, strictly increasing per job
    at: datetime = Field(default_factory=utcnow)
    level: Literal["info", "warn", "error"] = "info"
    agent: str = ""
    task_key: str | None = None
    message: str


class Artifact(BaseModel):
    job_id: str
    kind: str   # see ARTIFACT KINDS below
    key: str    # e.g. product key "p1" or prospect id; "main" for singletons
    data: dict[str, Any]
    updated_at: datetime = Field(default_factory=utcnow)


class HandlerResult(BaseModel):
    detail: str = ""
    new_tasks: list[TaskSpec] = Field(default_factory=list)


# ARTIFACT KINDS (kind → data model, key):
#   producer_profile   → CompanyProfile                  key "main"
#   product_intel      → ProductIntelligence             key product key ("p1", "p2", …)
#   regulatory         → RegulatoryChecklist             key product key
#   market             → MarketEvidence                  key product key
#   pricing            → LandedCostScenario              key product key
#   specsheet          → SpecSheet                       key product key
#   candidates         → CandidateList                   key "main"
#   dossier            → ProspectDossier                 key prospect id
#   match              → MatchResult                     key prospect id
#   shortlist          → Shortlist                       key "main"
#   proposal           → Proposal (+simulated_objections) key prospect id
#   followup           → FollowUpPlan                    key "main"
#   qa                 → QAReport                        key "main"
#   next_actions       → NextActionList                  key "main"
#   report             → Report                          key "main"
#   telemetry          → TelemetryLog                    key task key (one per task that called a model)
#   response           → BuyerResponse (real replies)     key response id
ARTIFACT_KINDS = ("producer_profile", "product_intel", "regulatory", "market", "pricing", "specsheet", "candidates",
                  "dossier", "match", "shortlist", "proposal", "followup", "qa", "next_actions", "report",
                  "telemetry", "response")

# Product keys: products are keyed "p1", "p2", … in the order of company.products. The first is the PRIMARY
# product used for buyer discovery and proposals in the MVP.


# =============================================================================
# New artifact models (v2)
# =============================================================================
class RegulatoryItem(BaseModel):
    topic: str
    authority: str = Field(examples=["MHLW (quarantine stations)", "MAFF Animal Quarantine Service",
                                     "Japan Customs", "Consumer Affairs Agency", "MAFF (Organic JAS)"])
    requirement_summary: str
    applies_because: str
    official_source_url: str | None = Field(default=None, description="Official page; only from the curated knowledge base.")
    priority: Literal["blocker", "important", "check"] = "important"
    status: Literal["needs_human_verification"] = "needs_human_verification"


class RegulatoryChecklist(BaseModel):
    product_name: str
    category: str
    items: list[RegulatoryItem]
    disclaimer: str = ("Orientation only — not legal advice. Confirm every item with the importer of record, a customs "
                       "broker or the competent Japanese authority before shipping.")


class LandedCostInput(BaseModel):
    exw_price_eur: float = Field(gt=0, description="Ex-works price per retail unit.")
    units: int = Field(default=1200, gt=0, description="Units in the shipment (e.g. one pallet).")
    freight_eur_total: float = Field(default=1800.0, ge=0, description="Sea/air freight + EU export handling.")
    insurance_pct: float = Field(default=0.5, ge=0)
    tariff_pct: float = Field(default=0.0, ge=0, description="Applied duty rate; check EPA preferential rate.")
    consumption_tax_pct: float = Field(default=8.0, ge=0, description="Food items: reduced rate; confirm per product.")
    import_costs_jpy_total: float = Field(default=150000.0, ge=0, description="Customs clearance, inspection, labels, inland.")
    importer_margin_pct: float = Field(default=25.0, ge=0)
    wholesale_margin_pct: float = Field(default=10.0, ge=0)
    retail_margin_pct: float = Field(default=35.0, ge=0)
    fx_eur_jpy: float = Field(default=160.0, gt=0)


class CostLine(BaseModel):
    label: str
    jpy_per_unit: float
    note: str = ""


class LandedCostScenario(BaseModel):
    product_name: str
    input: LandedCostInput
    lines: list[CostLine]
    landed_cost_jpy: float = Field(description="Importer's cost per unit, duty-paid, before margins.")
    importer_price_jpy: float
    wholesale_price_jpy: float
    shelf_price_jpy: float = Field(description="Estimated consumer price incl. consumption tax.")
    shelf_price_multiple: float = Field(description="Shelf price ÷ EXW price in JPY.")
    assumptions: list[str]
    exw_price_source: Literal["producer", "default"] = Field(
        default="default", description="'producer' when the EXW price was entered by the producer; otherwise 'default'."
    )
    is_estimate: Literal[True] = True


class SpecField(BaseModel):
    label_ja: str
    label_en: str
    value: str
    status: Literal["provided", "to_confirm"] = "to_confirm"


class SpecSheet(BaseModel):
    """商品規格書 — the product specification sheet Japanese importers ask for."""
    product_name_ja: str
    product_name_en: str
    fields: list[SpecField]
    notes: list[str] = Field(default_factory=list)


class CandidateList(BaseModel):
    candidates: list[ProspectCandidate]
    queries: list[str] = Field(default_factory=list)
    source: str = Field(default="", description="seed | tavily | brave | serper | mock")


class Shortlist(BaseModel):
    prospect_ids: list[str] = Field(description="Ranked, best first; proposals are written for these.")
    rationale: str = ""


class FollowUpStep(BaseModel):
    prospect_id: str
    prospect_name: str
    step: str
    due_in_business_days: int
    channel: Literal["email", "phone", "sample", "meeting", "trade_fair", "other"] = "email"
    note: str = ""


class FollowUpPlan(BaseModel):
    steps: list[FollowUpStep]
    principles: list[str] = Field(default_factory=list)


class NextActionList(BaseModel):
    actions: list[NextAction]


class Report(BaseModel):
    markdown: str


class TelemetryLog(BaseModel):
    calls: list[dict[str, Any]]


class Citation(BaseModel):
    ref: str = Field(description="Evidence id or artifact reference, e.g. 'ev_123' or 'pricing:p1'.")
    label: str
    url: str | None = None
    status: VerificationStatus | None = None


class CopilotRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class CopilotAnswer(BaseModel):
    question: str
    answer: str
    citations: list[Citation]
    grounded: bool = Field(description="False when the workspace holds no evidence for the question.")
    mode: Literal["mock", "live"]


# =============================================================================
# The view model the web app renders (GET /jobs/{id}/workspace)
# =============================================================================
PipelineStage = Literal["discovered", "researched", "qualified", "proposal_drafted", "approved", "sent",
                        "replied", "declined"]


class ProductView(BaseModel):
    key: str
    input: ProductInput
    intel: ProductIntelligence | None = None
    regulatory: RegulatoryChecklist | None = None
    market: MarketEvidence | None = None
    pricing: LandedCostScenario | None = None
    specsheet: SpecSheet | None = None


class ProspectView(BaseModel):
    candidate: ProspectCandidate
    dossier: ProspectDossier | None = None
    match: MatchResult | None = None
    proposal: Proposal | None = None
    stage: PipelineStage = "discovered"
    adjusted_score: float | None = Field(default=None, description="Score after real buyer responses (learning loop).")
    responses: list[BuyerResponse] = Field(default_factory=list)


class TaskView(BaseModel):
    key: str
    kind: str
    agent: str
    status: TaskStatus
    deps: list[str]
    detail: str
    duration_ms: int | None = None


class Workspace(BaseModel):
    project: Project
    job: Job
    tasks: list[TaskView]
    events: list[Event] = Field(description="Most recent events, oldest first (max 200).")
    company: CompanyProfile | None = None
    products: list[ProductView] = Field(default_factory=list)
    prospects: list[ProspectView] = Field(default_factory=list, description="Sorted by adjusted score, best first.")
    shortlist: Shortlist | None = None
    followup: FollowUpPlan | None = None
    qa: QAReport | None = None
    next_actions: list[NextAction] = Field(default_factory=list)
    telemetry_summary: dict[str, Any] = Field(default_factory=dict,
                                              description="{calls, live_calls, prompt_tokens, completion_tokens, models}")


__all__ = [n for n in dir() if not n.startswith("_")]
_ = (Evidence, LanguageIssue, SimulatedObjection)

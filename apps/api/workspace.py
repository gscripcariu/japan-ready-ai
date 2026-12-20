"""Workspace assembly and human-in-the-loop actions on proposals (docs/v2/CONTRACTS.md §4).

``build_workspace`` turns the raw artifacts of a job into the single :class:`core.contracts.Workspace` view model
the web app renders. It is defensive: an artifact that does not validate against its model is left out (and
logged) instead of breaking the whole page.

``approve_proposal`` / ``record_response`` keep the v1 rules:
  * approval is blocked while 【要確認】 placeholders remain or a deterministic language check fails;
  * approval only changes a status — the platform never sends anything;
  * a buyer response can only be recorded after approval, and is stored as artifact kind ``response``.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from core.contracts import (
    Artifact,
    BuyerResponse,
    CandidateList,
    CompanyProfile,
    Event,
    FollowUpPlan,
    LandedCostScenario,
    LanguageIssue,
    MarketEvidence,
    MatchResult,
    NextActionList,
    PipelineStage,
    ProductIntelligence,
    ProductView,
    Proposal,
    ProspectDossier,
    ProspectView,
    QAReport,
    RegulatoryChecklist,
    Shortlist,
    SpecSheet,
    TaskView,
    Workspace,
    new_id,
)
from core.scoring import adjusted_score
from core.store import Store

log = logging.getLogger(__name__)
M = TypeVar("M", bound=BaseModel)

Outcome = Literal["positive", "neutral", "negative", "no_reply"]
_EVENT_PAGE = 500


class ProposalNotFound(KeyError):
    """No proposal artifact exists for this job/prospect."""


class ProposalRuleError(ValueError):
    """A product rule blocks the requested transition (mapped to HTTP 422)."""


# =============================================================================
# Workspace
# =============================================================================
def _load(model: type[M], artifact: Artifact | None) -> M | None:
    if artifact is None:
        return None
    try:
        return model.model_validate(artifact.data)
    except ValidationError as err:
        log.warning("Ignoring invalid %s/%s artifact for job %s: %s", artifact.kind, artifact.key, artifact.job_id,
                    err.errors()[:3])
        return None


def _index(store: Store, job_id: str, kind: str, model: type[M]) -> dict[str, M]:
    out: dict[str, M] = {}
    for a in store.list_artifacts(job_id, kind):
        value = _load(model, a)
        if value is not None:
            out[a.key] = value
    return out


def _recent_events(store: Store, job_id: str, limit: int) -> list[Event]:
    """The last ``limit`` events, oldest first (the store only pages forward)."""
    limit = max(0, min(limit, 200))
    tail: list[Event] = []
    after = 0
    while True:
        page = store.list_events(job_id, after_seq=after, limit=_EVENT_PAGE)
        tail = (tail + page)[-limit:] if limit else []
        if len(page) < _EVENT_PAGE:
            return tail
        after = page[-1].seq


def stage_for(view: ProspectView) -> PipelineStage:
    """declined/replied/sent/approved from the proposal status, else drafted → qualified → researched → discovered."""
    if view.proposal is not None:
        if view.proposal.status in ("declined", "replied", "sent", "approved"):
            return view.proposal.status
        return "proposal_drafted"
    if view.match is not None and view.match.tier != "review":
        return "qualified"
    if view.dossier is not None:
        return "researched"
    return "discovered"


def telemetry_summary(store: Store, job_id: str) -> dict[str, Any]:
    calls = [c for a in store.list_artifacts(job_id, "telemetry") for c in a.data.get("calls", []) if isinstance(c, dict)]

    def _int(v: Any) -> int:
        return v if isinstance(v, int) else 0

    return {
        "calls": len(calls),
        "live_calls": sum(1 for c in calls if c.get("mode") == "live"),
        "prompt_tokens": sum(_int(c.get("prompt_tokens")) for c in calls),
        "completion_tokens": sum(_int(c.get("completion_tokens")) for c in calls),
        "models": sorted({str(c["model"]) for c in calls if c.get("model")}),
    }


def build_workspace(store: Store, job_id: str, events_limit: int = 200) -> Workspace:
    """Assemble the UI view model of one job. Raises KeyError when the job or its project is missing."""
    job = store.get_job(job_id)
    if job is None:
        raise KeyError(job_id)
    project = store.get_project(job.project_id)
    if project is None:
        raise KeyError(job.project_id)

    tasks = [TaskView(key=t.key, kind=t.kind, agent=t.agent or t.kind, status=t.status, deps=t.deps,
                      detail=t.detail or (t.error or ""), duration_ms=t.duration_ms)
             for t in store.list_tasks(job_id)]

    def one(kind: str, model: type[M], key: str = "main") -> M | None:
        return _load(model, store.get_artifact(job_id, kind, key))

    company = one("producer_profile", CompanyProfile) or project.company

    # ------------------------------------------------------------------ products p1..pN
    intel = _index(store, job_id, "product_intel", ProductIntelligence)
    regulatory = _index(store, job_id, "regulatory", RegulatoryChecklist)
    market = _index(store, job_id, "market", MarketEvidence)
    pricing = _index(store, job_id, "pricing", LandedCostScenario)
    specsheet = _index(store, job_id, "specsheet", SpecSheet)
    products = [ProductView(key=f"p{i}", input=p, intel=intel.get(f"p{i}"), regulatory=regulatory.get(f"p{i}"),
                            market=market.get(f"p{i}"), pricing=pricing.get(f"p{i}"), specsheet=specsheet.get(f"p{i}"))
                for i, p in enumerate(company.products if company else [], start=1)]

    # ------------------------------------------------------------------ prospects
    candidates = one("candidates", CandidateList)
    dossiers = _index(store, job_id, "dossier", ProspectDossier)
    matches = _index(store, job_id, "match", MatchResult)
    proposals = _index(store, job_id, "proposal", Proposal)
    responses = sorted(_index(store, job_id, "response", BuyerResponse).values(), key=lambda r: r.recorded_at)
    by_proposal: dict[str, list[BuyerResponse]] = {}
    for r in responses:
        by_proposal.setdefault(r.proposal_id, []).append(r)

    prospects: list[ProspectView] = []
    seen: set[str] = set()
    for c in candidates.candidates if candidates else []:
        if c.id in seen:
            continue
        seen.add(c.id)
        proposal = proposals.get(c.id)
        match = matches.get(c.id)
        rs = by_proposal.get(proposal.id, []) if proposal else []
        view = ProspectView(candidate=c, dossier=dossiers.get(c.id), match=match, proposal=proposal, responses=rs,
                            adjusted_score=adjusted_score(match.score, [r.outcome for r in rs]) if match else None)
        view.stage = stage_for(view)
        prospects.append(view)
    prospects.sort(key=lambda v: (v.adjusted_score is None, -(v.adjusted_score or 0.0), v.candidate.name.lower()))

    next_actions = one("next_actions", NextActionList)
    return Workspace(
        project=project, job=job, tasks=tasks, events=_recent_events(store, job_id, events_limit), company=company,
        products=products, prospects=prospects, shortlist=one("shortlist", Shortlist),
        followup=one("followup", FollowUpPlan), qa=one("qa", QAReport),
        next_actions=next_actions.actions if next_actions else [], telemetry_summary=telemetry_summary(store, job_id),
    )


# =============================================================================
# Human-in-the-loop: approval and real buyer responses
# =============================================================================
_PLACEHOLDER = re.compile(r"【要確認[:：]([^】]+)】")


def _find_placeholders(text: str) -> list[str]:
    try:
        from agents.localization import find_placeholders
        return find_placeholders(text)
    except ImportError:  # agents package reorganised — same rule, local copy
        return [m.strip() for m in _PLACEHOLDER.findall(text)]


def _language_issues(body: str, subject: str, names: tuple[str, ...]) -> list[LanguageIssue]:
    try:
        from agents.localization import language_issues
        return language_issues(body, subject, names)
    except ImportError:
        from core.japanese_checks import check_letter
        return [LanguageIssue(code=i.code, level=i.level, message=i.message)
                for i in check_letter(body, subject, allowed_names=names)]


def _get_proposal(store: Store, job_id: str, prospect_id: str) -> Proposal:
    if store.get_job(job_id) is None:
        raise ProposalNotFound(f"Job {job_id} not found")
    proposal = _load(Proposal, store.get_artifact(job_id, "proposal", prospect_id))
    if proposal is None:
        raise ProposalNotFound(f"No proposal for prospect {prospect_id}")
    return proposal


def _audit(store: Store, job_id: str, prospect_id: str, message: str) -> None:
    store.append_event(Event(job_id=job_id, agent="Human review", task_key=f"proposal:{prospect_id}", message=message))


def approve_proposal(store: Store, job_id: str, prospect_id: str, approved_by: str,
                     subject_ja: str | None = None, body_ja: str | None = None) -> Proposal:
    """Apply optional edits, re-run the deterministic checks and mark the proposal approved (nothing is sent)."""
    p = _get_proposal(store, job_id, prospect_id)
    if p.status != "draft":
        raise ProposalRuleError(f"Proposal is already {p.status}.")
    if not approved_by.strip():
        raise ProposalRuleError("approved_by is required.")
    if subject_ja is not None and subject_ja.strip():
        p.subject_ja = subject_ja
    if body_ja is not None and body_ja.strip():
        p.body_ja = body_ja
    p.placeholders_to_fill = _find_placeholders(p.subject_ja + "\n" + p.body_ja)
    if p.placeholders_to_fill:
        raise ProposalRuleError(f"Cannot approve: {len(p.placeholders_to_fill)} 【要確認】 placeholder(s) remain: "
                                + "; ".join(p.placeholders_to_fill[:5]))
    p.language_issues = _language_issues(p.body_ja, p.subject_ja, (p.prospect_name,))
    blocking = [i.message for i in p.language_issues if i.level == "fail"]
    if blocking:
        raise ProposalRuleError("Cannot approve: " + "; ".join(blocking))
    p.status = "approved"
    store.put_artifact(Artifact(job_id=job_id, kind="proposal", key=prospect_id, data=p.model_dump(mode="json")))
    _audit(store, job_id, prospect_id, f"Proposal to {p.prospect_name} approved by {approved_by.strip()[:120]} "
                                       "(status change only — the platform never sends messages).")
    return p


_STATUS_AFTER: dict[str, Literal["replied", "declined", "sent"]] = {
    "positive": "replied", "neutral": "replied", "negative": "declined", "no_reply": "sent",
}


def record_response(store: Store, job_id: str, prospect_id: str, outcome: Outcome, notes: str = "") -> BuyerResponse:
    """Record a REAL buyer response (entered by a human). Only allowed once the proposal was approved."""
    p = _get_proposal(store, job_id, prospect_id)
    if p.status == "draft":
        raise ProposalRuleError("Approve and send the proposal before recording a buyer response.")
    resp = BuyerResponse(proposal_id=p.id, outcome=outcome, notes=notes)
    store.put_artifact(Artifact(job_id=job_id, kind="response", key=new_id("rsp"), data=resp.model_dump(mode="json")))
    p.status = _STATUS_AFTER[outcome]
    store.put_artifact(Artifact(job_id=job_id, kind="proposal", key=prospect_id, data=p.model_dump(mode="json")))
    _audit(store, job_id, prospect_id, f"Real buyer response recorded for {p.prospect_name}: {outcome}.")
    return resp


__all__ = ["build_workspace", "approve_proposal", "record_response", "stage_for", "telemetry_summary",
           "ProposalNotFound", "ProposalRuleError"]

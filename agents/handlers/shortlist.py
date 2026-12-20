"""Shortlist Strategist — ranks scored prospects and fans out the writing, follow-up, audit and report tasks.

Runs with ``tolerate_failed_deps``: a prospect whose scoring failed is simply absent from the ranking.
"""
from __future__ import annotations

from agents.handlers._common import PRIMARY, company_of, product_keys, spec
from core.contracts import CandidateList, HandlerResult, MatchResult, Shortlist, Task, TaskSpec
from core.runtime import TaskContext

PRODUCT_TASK_KINDS = ("product", "regulatory", "market", "pricing", "specsheet")


def rank(matches: list[MatchResult], top: int) -> list[MatchResult]:
    return sorted(matches, key=lambda m: (-m.score, m.prospect_name))[:top]


def downstream_tasks(product_keys_: list[str], prospect_ids: list[str], shortlisted: list[str]) -> list[TaskSpec]:
    proposal_keys = [f"proposal:{pid}" for pid in shortlisted]
    tasks = [spec(k, "proposal", ["shortlist", f"specsheet:{PRIMARY}"], {"prospect_id": pid})
             for k, pid in zip(proposal_keys, shortlisted, strict=True)]
    # Tolerant so one failed proposal does not cancel the plan for the others.
    tasks.append(spec("followup", "followup", proposal_keys or ["shortlist"], tolerate=True))
    audited = (["intake", "discovery", "shortlist", "followup"]
               + [f"{kind}:{k}" for k in product_keys_ for kind in PRODUCT_TASK_KINDS]
               + [f"{kind}:{pid}" for pid in prospect_ids for kind in ("dossier", "match")]
               + proposal_keys)
    tasks.append(spec("qa", "qa", audited, tolerate=True))
    tasks.append(spec("report", "report", ["qa"], tolerate=True))
    return tasks


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    matches = list(ctx.artifacts("match", MatchResult).values())
    top = rank(matches, ctx.project.settings.top_proposals)
    ids = [m.prospect_id for m in top]
    review = [m.prospect_name for m in top if m.tier == "review"]
    if top:
        rationale = (f"Top {len(top)} of {len(matches)} scored prospect(s) by internal fit score: "
                     + "; ".join(f"{m.prospect_name} {m.score} ({m.tier})" for m in top) + ".")
        if review:
            rationale += (f" {len(review)} shortlisted prospect(s) are in the 'review' tier — research them further "
                          "before sending anything.")
    else:
        rationale = "No prospect could be scored, so no proposals are drafted. Add prospects and re-run."
    ctx.put("shortlist", "main", Shortlist(prospect_ids=ids, rationale=rationale))
    cands = ctx.artifact("candidates", "main", CandidateList)
    prospect_ids = [c.id for c in cands.candidates] if cands else [m.prospect_id for m in matches]
    ctx.log(rationale, "info" if top else "warn")
    return HandlerResult(detail=f"{len(ids)} shortlisted of {len(matches)} scored",
                         new_tasks=downstream_tasks(product_keys(company_of(ctx)), prospect_ids, ids))

"""Buyer Intelligence — evidence dossier per prospect (v1 BuyerIntelligence).

Never raises for an unreachable site or a malformed model answer: the honest outcome is an "unreachable"
dossier whose only claim is UNKNOWN, so one bad prospect never sinks the run.
"""
from __future__ import annotations

import logging

from agents.buyer_intelligence import BuyerIntelligence, unreachable_dossier
from agents.handlers._common import PRIMARY, agent_ctx, intel_of
from core.contracts import CandidateList, HandlerResult, Task
from core.runtime import TaskContext
from core.schemas import VerificationStatus

log = logging.getLogger(__name__)


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    pid = task.params.get("prospect_id") or task.key.split(":", 1)[-1]
    cands = ctx.artifact("candidates", "main", CandidateList)
    prospect = next((c for c in (cands.candidates if cands else []) if c.id == pid), None)
    if prospect is None:
        raise RuntimeError(f"Prospect {pid} is not in the candidate list.")
    agent = BuyerIntelligence(agent_ctx(ctx))
    failed = False
    try:
        dossier = agent.run(prospect, intel_of(ctx, PRIMARY))
    except Exception as err:  # noqa: BLE001 — isolate: an honest unreachable dossier instead of a failure
        log.warning("Research failed for %s: %s", prospect.name, err)
        ctx.log(f"Research failed for {prospect.name}: {str(err)[:160]}", "warn")
        dossier = unreachable_dossier(prospect, f"research error: {str(err)[:200]}", agent.name)
        failed = True
    ctx.put("dossier", pid, dossier)
    verified = sum(1 for e in dossier.evidence if e.status == VerificationStatus.VERIFIED)
    reachable = not failed and (bool(dossier.business_activities) or prospect.is_illustrative)
    ctx.log(f"{prospect.name}: {len(dossier.evidence)} claim(s), {verified} verified"
            + ("" if reachable else " — website could not be analysed"), "info" if reachable else "warn")
    return HandlerResult(detail=f"{verified}/{len(dossier.evidence)} claims verified"
                                + ("" if reachable else " (unreachable)"))

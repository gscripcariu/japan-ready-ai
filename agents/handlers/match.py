"""Fit Scoring — explainable match per prospect (v1 Matchmaking, incl. the unverified cap)."""
from __future__ import annotations

from agents.handlers._common import PRIMARY, agent_ctx, intel_of
from agents.matchmaking import Matchmaking
from core.contracts import HandlerResult, ProspectDossier, Task
from core.runtime import TaskContext


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    pid = task.params.get("prospect_id") or task.key.split(":", 1)[-1]
    dossier = ctx.artifact("dossier", pid, ProspectDossier)
    if dossier is None:
        raise RuntimeError(f"Dossier for {pid} is missing.")
    match = Matchmaking(agent_ctx(ctx)).run(intel_of(ctx, PRIMARY), dossier)
    ctx.put("match", pid, match)
    ctx.log(f"{match.prospect_name}: {match.score} ({match.tier})")
    return HandlerResult(detail=f"Score {match.score} — {match.tier}")

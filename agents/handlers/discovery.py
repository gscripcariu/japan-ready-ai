"""Buyer Discovery — grounded candidate list (v1 BuyerDiscovery + ground_picks) and the per-prospect fan-out."""
from __future__ import annotations

from agents.buyer_discovery import BuyerDiscovery, build_queries
from agents.handlers._common import PRIMARY, agent_ctx, company_of, intel_of, product_of, spec
from core.contracts import CandidateList, HandlerResult, Task, TaskSpec
from core.runtime import TaskContext


def prospect_tasks(prospect_ids: list[str]) -> list[TaskSpec]:
    tasks: list[TaskSpec] = []
    for pid in prospect_ids:
        tasks.append(spec(f"dossier:{pid}", "dossier", ["discovery"], {"prospect_id": pid}))
        tasks.append(spec(f"match:{pid}", "match", [f"dossier:{pid}", f"product:{PRIMARY}"], {"prospect_id": pid}))
    tasks.append(spec("shortlist", "shortlist", [f"match:{pid}" for pid in prospect_ids], tolerate=True))
    return tasks


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    product = product_of(company_of(ctx), PRIMARY)
    intel = intel_of(ctx, PRIMARY)
    candidates = BuyerDiscovery(agent_ctx(ctx)).run(product.category, intel)[: ctx.project.settings.max_prospects]
    mock = ctx.settings.is_mock
    source = "mock" if mock else getattr(ctx.search, "name", "search")
    result = CandidateList(candidates=candidates, queries=[] if mock else build_queries(product.category), source=source)
    ctx.put("candidates", "main", result)
    illustrative = sum(c.is_illustrative for c in candidates)
    if not candidates:
        ctx.log("No prospects found. Add curated prospects to the seed file or configure a search provider.", "warn")
    else:
        ctx.log(f"{len(candidates)} candidate(s) from {source}" + (f", {illustrative} illustrative" if illustrative else ""))
    return HandlerResult(detail=f"{len(candidates)} candidates ({illustrative} illustrative) via {source}",
                         new_tasks=prospect_tasks([c.id for c in candidates]))

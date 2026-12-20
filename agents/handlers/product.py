"""Product Analyst — Japan-readiness per product (v1 ProductAnalyst logic)."""
from __future__ import annotations

from agents.handlers._common import agent_ctx, company_of, product_key, product_of
from agents.product_analyst import ProductAnalyst
from core.contracts import HandlerResult, Task
from core.runtime import TaskContext


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    key = product_key(task.params, task.key)
    company = company_of(ctx)
    product = product_of(company, key)
    intel = ProductAnalyst(agent_ctx(ctx)).run(company, product)
    ctx.put("product_intel", key, intel)
    ctx.log(f"{product.name}: readiness {intel.readiness_score}/100, {len(intel.readiness_gaps)} gap(s).")
    return HandlerResult(detail=f"Readiness {intel.readiness_score}/100, {len(intel.regulatory_flags)} regulatory flags")

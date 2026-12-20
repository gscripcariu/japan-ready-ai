"""Market Intelligence — sector evidence per product (v1 MarketResearcher logic)."""
from __future__ import annotations

from agents.handlers._common import agent_ctx, company_of, intel_of, product_key, product_of
from agents.market_researcher import MarketResearcher
from core.contracts import HandlerResult, Task
from core.runtime import TaskContext
from core.schemas import VerificationStatus


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    key = product_key(task.params, task.key)
    product = product_of(company_of(ctx), key)
    market = MarketResearcher(agent_ctx(ctx)).run(product.category, intel_of(ctx, key))
    ctx.put("market", key, market)
    verified = sum(1 for o in market.observations if o.status == VerificationStatus.VERIFIED)
    ctx.log(f"{product.name}: {len(market.observations)} observation(s), {verified} verified.")
    return HandlerResult(detail=f"{len(market.observations)} observations ({verified} verified)")

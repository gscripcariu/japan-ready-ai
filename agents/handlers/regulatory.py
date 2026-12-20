"""Regulatory Navigator — product-specific checklist from the curated knowledge base.

The model (live mode) may only *select, prioritise and explain* entries of ``core/knowledge``; it sees the
candidate entries by id and cannot add rules or URLs. Ids it returns that are not candidates are dropped in
code, and core entries (including every blocker) are always kept.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from agents.base import HOUSE_RULES
from agents.handlers._common import company_of, product_key, product_of
from core.contracts import HandlerResult, ProductIntelligence, Task
from core.knowledge import build_checklist, candidate_items, classify_category, mentions_organic
from core.runtime import TaskContext

SYSTEM = HOUSE_RULES + """
Role: Regulatory Navigator. You receive one food product and a numbered list of entries from a curated
knowledge base of Japanese import rules. Select the entries that apply to THIS product, set a priority
(blocker / important / check) and write one factual sentence on why each applies, based only on the product
data. You may only return ids from the list. Do not invent rules, numbers, authorities or links."""


class RegulatoryPick(BaseModel):
    id: str
    applies_because: str
    priority: Literal["blocker", "important", "check"] | None = None


class RegulatorySelection(BaseModel):
    items: list[RegulatoryPick]


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    key = product_key(task.params, task.key)
    product = product_of(company_of(ctx), key)
    category = classify_category(product.category, product.name, product.description)
    selected = None
    if not ctx.settings.is_mock:
        candidates = candidate_items(category, mentions_organic(product))
        intel = ctx.artifact("product_intel", key, ProductIntelligence)
        listing = "\n".join(f"- id={i.id} | {i.topic} | {i.authority} | default={i.priority}: {i.summary}"
                            for i in candidates)
        sel = ctx.llm.generate(
            agent="regulatory", system=SYSTEM,
            user=(f"PRODUCT: {product.model_dump_json()}\n"
                  f"FLAGS FROM PRODUCT ANALYST: {[f.topic for f in intel.regulatory_flags] if intel else []}\n\n"
                  f"KNOWLEDGE-BASE ENTRIES:\n{listing}"),
            output_model=RegulatorySelection, mock_factory=lambda: RegulatorySelection(items=[]),
        )
        allowed = {i.id for i in candidates}
        unknown = [p.id for p in sel.items if p.id not in allowed]
        if unknown:
            ctx.log(f"Ignored {len(unknown)} id(s) not in the knowledge base: {', '.join(unknown[:5])}", "warn")
        selected = [(p.id, p.applies_because, p.priority) for p in sel.items]
    checklist = build_checklist(product, category, selected)
    ctx.put("regulatory", key, checklist)
    blockers = sum(1 for i in checklist.items if i.priority == "blocker")
    ctx.log(f"{product.name}: {len(checklist.items)} topics ({blockers} blocker) for {checklist.category}.")
    return HandlerResult(detail=f"{len(checklist.items)} regulatory topics, {blockers} blocker(s) — {checklist.category}")

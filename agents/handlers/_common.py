"""Shared helpers for v2 task handlers.

Handlers are thin: they read artifacts, call the proven v1 agent logic through an ``AgentContext`` adapter,
and write one typed artifact. The helpers here keep that boilerplate in one place.
"""
from __future__ import annotations

import re

from agents.base import AgentContext
from core.contracts import CompanyProfile, ProductInput, ProductIntelligence, TaskSpec
from core.runtime import TaskContext

PRIMARY = "p1"
MAX_PRODUCTS = 5  # per job; keeps a full live run inside a few minutes

# kind → display name for the live agent console (re-exported by agents/registry.py).
AGENT_NAMES: dict[str, str] = {
    "intake": "Intake Agent",
    "product": "Product Analyst",
    "regulatory": "Regulatory Navigator",
    "market": "Market Intelligence",
    "pricing": "Pricing Strategist",
    "specsheet": "Spec-Sheet Writer",
    "discovery": "Buyer Discovery",
    "dossier": "Buyer Intelligence",
    "match": "Fit Scoring",
    "shortlist": "Shortlist Strategist",
    "proposal": "Japanese Proposal Writer",
    "followup": "Follow-up Planner",
    "qa": "Evidence Auditor",
    "report": "Report Writer",
}


def agent_ctx(ctx: TaskContext) -> AgentContext:
    """Adapt the v2 TaskContext to the v1 AgentContext so v1 agents run unchanged.

    Project-level limits override the global defaults (v1 agents read them from settings).
    """
    s = ctx.project.settings
    settings = ctx.settings.model_copy(update={"max_prospects": s.max_prospects,
                                               "max_dossiers": s.max_prospects})
    return AgentContext(settings=settings, llm=ctx.llm, search=ctx.search, fetcher=ctx.fetcher)


def product_keys(company: CompanyProfile) -> list[str]:
    return [f"p{i}" for i in range(1, min(len(company.products), MAX_PRODUCTS) + 1)]


def company_of(ctx: TaskContext) -> CompanyProfile:
    company = ctx.artifact("producer_profile", "main", CompanyProfile) or ctx.project.company
    if company is None:
        raise RuntimeError("No producer profile: the Intake task has not produced one.")
    return company


def product_key(task_params: dict, task_key: str) -> str:
    key = task_params.get("product") or (task_key.split(":", 1)[1] if ":" in task_key else PRIMARY)
    if not re.fullmatch(r"p\d+", key):
        raise ValueError(f"Invalid product key {key!r}")
    return key


def product_of(company: CompanyProfile, key: str) -> ProductInput:
    idx = int(key[1:]) - 1
    if not 0 <= idx < len(company.products):
        raise RuntimeError(f"Product {key} does not exist in the producer profile.")
    return company.products[idx]


def intel_of(ctx: TaskContext, key: str) -> ProductIntelligence:
    intel = ctx.artifact("product_intel", key, ProductIntelligence)
    if intel is None:
        raise RuntimeError(f"Product intelligence for {key} is missing.")
    return intel


def spec(key: str, kind: str, deps: list[str], params: dict | None = None, tolerate: bool = False) -> TaskSpec:
    return TaskSpec(key=key, kind=kind, deps=deps, agent=AGENT_NAMES[kind], params=params or {},
                    tolerate_failed_deps=tolerate)


def is_illustrative_run(ctx: TaskContext, company: CompanyProfile | None = None) -> bool:
    return ctx.settings.is_mock or bool(company and company.is_illustrative)

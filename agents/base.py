"""Shared agent plumbing.

An agent is a small, testable unit: typed input -> prompt -> validated output.
Agents are NOT long-running autonomous services; the orchestrator calls them
in order (see docs/ARCHITECTURE.md, "Why workflows, not free-roaming agents").
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.config import Settings, get_settings
from integrations.fireworks import LLMClient
from integrations.search import SearchAdapter, get_search_adapter
from integrations.sources import SourceFetcher

HOUSE_RULES = """You are part of Japan-Ready AI, an evidence-first market-entry assistant
helping Romanian food producers find Japanese buyers.
Non-negotiable rules:
1. Never invent companies, people, email addresses, phone numbers, prices, volumes,
   certifications, purchasing interest or business relationships.
2. If you do not know something, say so and list it as an unknown.
3. Separate facts (backed by a quoted source excerpt) from your own inferences.
4. Japanese regulation, tariffs and labelling rules must be flagged for human
   verification — never presented as settled advice.
5. Write concisely and professionally."""


@dataclass
class AgentContext:
    settings: Settings = field(default_factory=get_settings)
    llm: LLMClient | None = None
    search: SearchAdapter | None = None
    fetcher: SourceFetcher | None = None

    def __post_init__(self) -> None:
        self.llm = self.llm or LLMClient(self.settings)
        self.search = self.search or get_search_adapter(self.settings)
        self.fetcher = self.fetcher or SourceFetcher(self.settings)


class Agent:
    name: str = "agent"

    def __init__(self, ctx: AgentContext):
        self.ctx = ctx

    @property
    def mock(self) -> bool:
        return self.ctx.settings.is_mock

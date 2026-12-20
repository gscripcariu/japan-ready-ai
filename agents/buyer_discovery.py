"""Buyer Discovery — finds candidate Japanese buyers from REAL search results only.

Grounding guarantee: the model only chooses among numbered search results.
The company name, URL and source of every candidate come from the result it
picked. A candidate that does not map to a real result is discarded in code.
"""
from __future__ import annotations

from urllib.parse import urlparse

from pydantic import BaseModel

from agents.base import HOUSE_RULES, Agent
from core.schemas import ChannelType, ProductIntelligence, ProspectCandidate
from integrations.search import SearchResult

SYSTEM = HOUSE_RULES + """
Role: Buyer Discovery. You receive numbered web search results. Select ONLY
results that are the website of a Japanese company that could plausibly import,
distribute or retail the product (importers, trading companies, distributors,
department stores, specialty retailers, e-commerce). Reject directories, news,
blogs, marketplaces listings and non-Japanese companies. For each selection give
the result number, the company name as written in the result, a channel type
and a one-sentence reason. Never add companies that are not in the results."""


class DiscoveryPick(BaseModel):
    result_index: int
    company_name: str
    channel_type: ChannelType
    reason: str


class DiscoveryPicks(BaseModel):
    selections: list[DiscoveryPick]


def build_queries(category: str) -> list[str]:
    return [
        f"{category} 輸入 商社 ヨーロッパ",          # importer / trading company, Europe
        f"{category} 輸入食品 卸 会社",              # imported food wholesaler
        f"欧州 高級食材 輸入 {category}",           # European premium ingredients import
        f"Japan importer European {category} specialty food",
    ]


class BuyerDiscovery(Agent):
    name = "buyer_discovery"

    def run(self, category: str, intel: ProductIntelligence) -> list[ProspectCandidate]:
        if self.mock:
            return self._mock()
        results = self._collect(category)
        if not results:
            return []
        # Seed-file results were curated by a human: keep them without LLM filtering.
        if all(r.provider == "seed" for r in results):
            return [self._from_result(r, r.channel_type or "other", r.snippet) for r in results]
        listing = "\n".join(f"[{i}] {r.title} | {r.url}\n{r.snippet}" for i, r in enumerate(results))
        picks = self.ctx.llm.generate(
            agent=self.name, system=SYSTEM,
            user=f"Product: {intel.product_name}\nPositioning: {intel.japan_positioning}\n\nResults:\n{listing}",
            output_model=DiscoveryPicks, mock_factory=lambda: DiscoveryPicks(selections=[]),
        )
        return ground_picks(picks.selections, results, self.ctx.settings.max_prospects)

    def _collect(self, category: str) -> list[SearchResult]:
        seen, out = set(), []
        for q in build_queries(category):
            for r in self.ctx.search.search(q, max_results=10):
                host = urlparse(r.url).netloc.lower()
                if host and host not in seen:
                    seen.add(host)
                    out.append(r)
        return out[: self.ctx.settings.max_prospects * 2]

    @staticmethod
    def _from_result(r: SearchResult, channel: str, reason: str) -> ProspectCandidate:
        return ProspectCandidate(
            name=r.title, website=r.url, channel_type=channel, location=r.location,
            discovery_source_url=r.url, discovery_reason=reason or f"Found via {r.provider}",
        )

    def _mock(self) -> list[ProspectCandidate]:
        specs = [
            ("A", "importer", "Tokyo", "Premium European food importer (illustrative)"),
            ("B", "distributor", "Osaka", "Specialty food distributor to retailers (illustrative)"),
            ("C", "department_store", "Tokyo", "Department-store food division (illustrative)"),
            ("D", "e_commerce", "Tokyo", "Premium gift e-commerce operator (illustrative)"),
            ("E", "food_service", "Yokohama", "Hotel & restaurant supplier (illustrative)"),
        ]
        return [
            ProspectCandidate(
                id=f"pr_demo_{k.lower()}", name=f"Illustrative Prospect {k}", website=None,
                channel_type=ch, location=loc, discovery_source_url=None,
                discovery_reason=f"{desc}. Mock mode — not a real company.", is_illustrative=True,
            )
            for k, ch, loc, desc in specs
        ]


def ground_picks(picks: list[DiscoveryPick], results: list[SearchResult], limit: int) -> list[ProspectCandidate]:
    """Keep only picks that point at a real result. This is the anti-hallucination gate."""
    out: list[ProspectCandidate] = []
    used: set[int] = set()
    for p in picks:
        if not (0 <= p.result_index < len(results)) or p.result_index in used:
            continue
        used.add(p.result_index)
        r = results[p.result_index]
        out.append(ProspectCandidate(
            name=p.company_name.strip() or r.title, website=r.url, channel_type=p.channel_type,
            location=r.location, discovery_source_url=r.url, discovery_reason=p.reason,
        ))
        if len(out) >= limit:
            break
    return out

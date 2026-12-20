"""Market Researcher — gathers sector evidence for the product category in Japan."""
from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel

from agents.base import HOUSE_RULES, Agent
from core.schemas import Evidence, MarketEvidence, ProductIntelligence, VerificationStatus
from integrations.sources import verify_excerpt

SYSTEM = HOUSE_RULES + """
Role: Market Researcher. You receive numbered search results about a food
category in Japan. Summarise the sector, the likely sales channels and risks.
For each observation, cite the result number and copy a SHORT exact excerpt
(10-200 characters) from that result's snippet. Observations without a citation
are allowed only as clearly-marked inferences."""


class MarketObservation(BaseModel):
    claim: str
    result_index: int | None = None
    excerpt: str | None = None


class MarketDraft(BaseModel):
    sector_summary: str
    channels: list[str]
    observations: list[MarketObservation]
    risks: list[str]


class MarketResearcher(Agent):
    name = "market_researcher"

    def run(self, category: str, intel: ProductIntelligence) -> MarketEvidence:
        if self.mock:
            return self._mock(category)
        queries = [f"{category} 輸入 日本 市場 動向", f"Japan import market {category} premium European"]
        results = []
        # A curated seed file lists companies, not market evidence — never cite it as market research.
        if getattr(self.ctx.search, "name", "") not in {"seed", "none"}:
            for q in queries:
                results.extend(self.ctx.search.search(q, max_results=6))
        listing = "\n".join(f"[{i}] {r.title} | {r.url}\n{r.snippet}" for i, r in enumerate(results))
        draft = self.ctx.llm.generate(
            agent=self.name, system=SYSTEM,
            user=f"Category: {category}\nPositioning: {intel.japan_positioning}\n\nSearch results:\n{listing or '(none)'}",
            output_model=MarketDraft, mock_factory=lambda: MarketDraft(sector_summary="", channels=[], observations=[], risks=[]),
        )
        now = datetime.now(UTC)
        obs: list[Evidence] = []
        for o in draft.observations:
            src = results[o.result_index] if o.result_index is not None and 0 <= o.result_index < len(results) else None
            ok = bool(src and verify_excerpt(o.excerpt, src.snippet, min_len=10))
            obs.append(Evidence(
                claim=o.claim,
                status=VerificationStatus.VERIFIED if ok else VerificationStatus.INFERRED,
                source_url=src.url if src else None, source_title=src.title if src else None,
                excerpt=o.excerpt if ok else None, retrieved_at=now if src else None,
                produced_by=self.name,
                note=None if ok else "Not matched to a source excerpt — treat as AI inference.",
            ))
        return MarketEvidence(sector_summary=draft.sector_summary, channels=draft.channels,
                              observations=obs, risks=draft.risks)

    def _mock(self, category: str) -> MarketEvidence:
        return MarketEvidence(
            sector_summary=(
                f"[Illustrative] Japanese demand for imported premium {category} is concentrated in "
                "specialty importers, department-store food halls and gift channels. Live mode replaces "
                "this paragraph with sourced findings."
            ),
            channels=["Specialty importers / trading companies", "Department-store food halls",
                      "Premium supermarkets", "E-commerce and gift catalogues"],
            observations=[
                Evidence(claim="Seasonal gift-giving (ochugen / oseibo) drives premium food purchases.",
                         status=VerificationStatus.INFERRED, produced_by=self.name,
                         note="General market knowledge; confirm with a current source in live mode."),
                Evidence(claim=f"Current import volume and price levels for {category} from the EU.",
                         status=VerificationStatus.UNKNOWN, produced_by=self.name,
                         note="Requires trade statistics (e.g. Japan Customs) — human to verify."),
            ],
            risks=["Long lead times and sea-freight shelf-life pressure",
                   "Labelling and import-notification costs borne by the importer",
                   "Competition from established Italian, French and Spanish specialties"],
        )

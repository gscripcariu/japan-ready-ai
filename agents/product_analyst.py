"""Product Analyst — turns a catalogue entry into Japan-market product intelligence."""
from __future__ import annotations

from agents.base import HOUSE_RULES, Agent
from core.schemas import CompanyProfile, ProductInput, ProductIntelligence, RegulatoryFlag

SYSTEM = HOUSE_RULES + """
Role: Product Analyst. Assess one product for the Japanese market.
Produce: key attributes, differentiators that would matter to a Japanese
importer, a proposed positioning, suitable channels, an internal readiness score
(0-100) with the gaps that lower it, regulatory topics requiring human
verification, and the assumptions you made."""

# Topics a Romanian food exporter must check before shipping to Japan.
# Deliberately phrased as questions to verify, not as legal advice.
BASE_FLAGS = [
    RegulatoryFlag(topic="Import notification under Japan's Food Sanitation Act",
                   why_it_matters="Food imports are notified to quarantine stations and may be inspected."),
    RegulatoryFlag(topic="Japanese-language labelling (Food Labeling Standards)",
                   why_it_matters="Ingredients, allergens, importer details and dates must appear in Japanese."),
    RegulatoryFlag(topic="Tariff treatment and EU-Japan EPA rules of origin",
                   why_it_matters="Preferential duty depends on origin documentation."),
    RegulatoryFlag(topic="Residue limits and permitted additives",
                   why_it_matters="Japanese maximum residue limits and additive lists can differ from EU rules."),
]


class ProductAnalyst(Agent):
    name = "product_analyst"

    def run(self, company: CompanyProfile, product: ProductInput) -> ProductIntelligence:
        user = (
            f"Company: {company.model_dump_json()}\n"
            f"Product to assess: {product.model_dump_json()}"
        )
        return self.ctx.llm.generate(
            agent=self.name, system=SYSTEM, user=user,
            output_model=ProductIntelligence, mock_factory=lambda: self._mock(company, product),
        )

    def _mock(self, company: CompanyProfile, p: ProductInput) -> ProductIntelligence:
        flags = list(BASE_FLAGS)
        text = f"{p.description} {' '.join(p.certifications)}".lower()
        if "organic" in text or "bio" in text:
            flags.append(RegulatoryFlag(
                topic="Organic JAS equivalence",
                why_it_matters="Products sold as 'organic' in Japan need Organic JAS certification or recognised equivalence."))
        if p.category.lower() in {"cheese", "charcuterie", "meat", "dairy"}:
            flags.append(RegulatoryFlag(
                topic="Animal-health and veterinary import conditions",
                why_it_matters="Animal-origin products may face additional MAFF requirements or bans by origin."))
        gaps = []
        if not p.certifications:
            gaps.append("No certifications listed (e.g. HACCP/ISO 22000/IFS) — importers will ask.")
        if not p.shelf_life:
            gaps.append("Shelf life not stated — critical for sea-freight to Japan (4–6 weeks).")
        if not p.price_range_eur and p.exw_price_eur is None:
            gaps.append("No export price list (EXW/FOB) prepared.")
        gaps.append("No Japanese-language product sheet yet.")
        score = max(30, 85 - 10 * (len(gaps) - 1))
        return ProductIntelligence(
            product_name=p.name,
            key_attributes=[p.category, *(p.certifications or []), p.packaging or "packaging not specified"],
            differentiators=[
                f"Origin story: {company.country} — rare in Japanese retail, a talking point for buyers",
                "Small-batch, traceable production",
                "Fits the Japanese premium-gift (ギフト) and specialty-food segments",
            ],
            japan_positioning=(
                f"Position {p.name} as a traceable, small-batch European specialty from {company.country}, "
                "aimed at specialty importers, department-store food halls and premium e-commerce, "
                "emphasising origin, craftsmanship and quality control rather than price."
            ),
            target_channels=["specialty food importer", "department-store food hall", "premium e-commerce"],
            readiness_score=score,
            readiness_gaps=gaps,
            regulatory_flags=flags,
            assumptions=["Mock mode: assessment generated from the submitted profile only, without research."],
        )

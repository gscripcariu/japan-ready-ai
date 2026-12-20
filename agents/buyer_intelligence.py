"""Buyer Intelligence — builds an evidence-backed dossier for one prospect.

Flow: fetch the prospect's public website -> the model extracts claims, each with
an exact excerpt -> code checks every excerpt against the fetched text.
Found = VERIFIED. Not found = UNKNOWN (needs a human). The model cannot mark
anything verified by itself.
"""
from __future__ import annotations

from pydantic import BaseModel

from agents.base import HOUSE_RULES, Agent
from core.schemas import Evidence, ProductIntelligence, ProspectCandidate, ProspectDossier, VerificationStatus
from integrations.sources import FetchedPage, verify_excerpt

SYSTEM = HOUSE_RULES + """
Role: Buyer Intelligence analyst. You receive the text of a Japanese company's
public website. Extract factual claims about what the company does, what it
imports or sells, its channels and its scale. For EVERY factual claim copy an
exact excerpt (15-200 characters, in the page's original language) that supports
it. Then list inferences about fit (marked as inferences, no excerpt needed) and
the open questions a human must answer (e.g. whether they accept new suppliers,
the right contact person, minimum volumes)."""


class DossierClaim(BaseModel):
    claim: str
    excerpt: str | None = None
    kind: str = "fact"  # "fact" or "inference"


class DossierDraft(BaseModel):
    summary: str
    business_activities: list[str]
    portfolio_signals: list[str]
    claims: list[DossierClaim]
    unknowns: list[str]


class BuyerIntelligence(Agent):
    name = "buyer_intelligence"

    def run(self, prospect: ProspectCandidate, intel: ProductIntelligence) -> ProspectDossier:
        if self.mock or prospect.is_illustrative:
            return self._mock(prospect)
        pages = self.ctx.fetcher.fetch_site(prospect.website) if prospect.website else []
        if not pages or not pages[0].ok:
            reason = (pages[0].error if pages else "no website") or "fetch failed"
            return unreachable_dossier(prospect, reason, self.name)
        website_text = "\n\n".join(f"--- PAGE {i + 1}: {pg.url} ---\n{pg.text}" for i, pg in enumerate(pages))
        draft = self.ctx.llm.generate(
            agent=self.name, system=SYSTEM,
            user=(f"Our product: {intel.product_name} — {intel.japan_positioning}\n"
                  f"Company: {prospect.name} ({prospect.website})\n\nWEBSITE TEXT:\n{website_text}"),
            output_model=DossierDraft,
            mock_factory=lambda: DossierDraft(summary="", business_activities=[], portfolio_signals=[], claims=[], unknowns=[]),
        )
        return ProspectDossier(
            prospect=prospect, summary=draft.summary, business_activities=draft.business_activities,
            portfolio_signals=draft.portfolio_signals, evidence=grade_claims(draft.claims, pages, self.name),
            unknowns=draft.unknowns,
        )

    def _mock(self, p: ProspectCandidate) -> ProspectDossier:
        demo = "https://example.org/illustrative"  # reserved domain: obviously not a real source
        note = "ILLUSTRATIVE DEMO DATA — not a real company or source."
        verified_n = {"A": 4, "B": 3, "C": 3, "D": 2, "E": 1}.get(p.name[-1], 2)
        facts = [
            f"Operates in the {p.channel_type.replace('_', ' ')} channel, based in {p.location}.",
            "Imports food products from European suppliers.",
            "Lists speciality and gift-oriented products in its catalogue.",
            "Supplies department stores and specialty retailers.",
        ]
        ev = [Evidence(claim=f, status=VerificationStatus.VERIFIED, source_url=f"{demo}/{p.id}",
                       source_title=f"{p.name} — company page", excerpt=f"[illustrative excerpt for: {f[:60]}]",
                       produced_by=self.name, note=note) for f in facts[:verified_n]]
        ev.append(Evidence(claim="May be interested in premium Romanian products.",
                           status=VerificationStatus.INFERRED, produced_by=self.name, note=note))
        ev.append(Evidence(claim="Whether the company is currently accepting new suppliers.",
                           status=VerificationStatus.UNKNOWN, produced_by=self.name, note=note))
        return ProspectDossier(
            prospect=p,
            summary=f"{p.name}: {p.discovery_reason}",
            business_activities=facts[:verified_n],
            portfolio_signals=["European specialty foods", "Gift-season assortments"],
            evidence=ev,
            unknowns=["Currently accepting new suppliers?", "Right buyer/contact person",
                      "Minimum order volumes and price expectations"],
        )


def unreachable_dossier(prospect: ProspectCandidate, reason: str, agent: str) -> ProspectDossier:
    """A dossier that honestly says research failed. Used for fetch errors and agent crashes alike."""
    return ProspectDossier(
        prospect=prospect, summary=f"Research could not be completed ({reason}). No claims extracted.",
        business_activities=[], portfolio_signals=[],
        evidence=[Evidence(claim="Company website content", status=VerificationStatus.UNKNOWN,
                           source_url=prospect.website, produced_by=agent, note=reason[:300])],
        unknowns=["Is the company active and relevant? Check the website manually."],
    )


def grade_claims(claims: list[DossierClaim], pages: FetchedPage | list[FetchedPage], agent: str) -> list[Evidence]:
    """Each factual claim is VERIFIED only if its excerpt is found on one of the fetched pages.

    The evidence records the specific page where the excerpt was found.
    """
    pages = [pages] if isinstance(pages, FetchedPage) else [p for p in pages if p.ok]
    out: list[Evidence] = []
    for c in claims:
        if c.kind == "inference":
            out.append(Evidence(claim=c.claim, status=VerificationStatus.INFERRED, produced_by=agent))
            continue
        hit = next((pg for pg in pages if verify_excerpt(c.excerpt, pg.text)), None)
        ref = hit or (pages[0] if pages else None)
        out.append(Evidence(
            claim=c.claim,
            status=VerificationStatus.VERIFIED if hit else VerificationStatus.UNKNOWN,
            source_url=ref.url if ref else None, source_title=ref.title if ref else None,
            excerpt=c.excerpt if hit else None, retrieved_at=ref.retrieved_at if ref else None, produced_by=agent,
            note=None if hit else "Quoted excerpt not found on the fetched pages — verify manually.",
        ))
    return out

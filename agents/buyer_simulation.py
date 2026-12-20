"""Buyer Simulation — rehearses likely objections.

Every output is labelled "AI-simulated — not real buyer feedback" by the schema
itself (a Literal field), so it cannot be presented as market validation.
"""
from __future__ import annotations

from pydantic import BaseModel

from agents.base import HOUSE_RULES, Agent
from core.schemas import ProductIntelligence, ProspectDossier, SimulatedObjection

SYSTEM = HOUSE_RULES + """
Role: Buyer-objection simulator. Role-play a cautious Japanese food buyer at the
company described. List the 3 most likely objections or questions (in Japanese
and English) and a short, honest suggested response for each. These are
rehearsal material, not predictions."""


class SimulationOutput(BaseModel):
    objections: list[SimulatedObjection]


class BuyerSimulation(Agent):
    name = "buyer_simulation"

    def run(self, intel: ProductIntelligence, dossier: ProspectDossier) -> list[SimulatedObjection]:
        sim = self.ctx.llm.generate(
            agent=self.name, system=SYSTEM,
            user=f"PRODUCT: {intel.model_dump_json()}\nBUYER: {dossier.summary}",
            output_model=SimulationOutput, mock_factory=self._mock, temperature=0.5,
        )
        return sim.objections[:5]

    @staticmethod
    def _mock() -> SimulationOutput:
        return SimulationOutput(objections=[
            SimulatedObjection(
                objection_en="Romanian food is unknown to our customers. How would we sell it?",
                objection_ja="ルーマニアの食品はお客様にまだ馴染みがありません。どのように販売すればよいでしょうか。",
                suggested_response_en="Offer storytelling material in Japanese and a small test order for a gift season."),
            SimulatedObjection(
                objection_en="What is the shelf life after arrival, and can you meet Japanese labelling?",
                objection_ja="到着後の賞味期限はどのくらいですか。日本の表示基準に対応できますか。",
                suggested_response_en="Give exact shelf life and offer to supply data for the importer's Japanese label."),
            SimulatedObjection(
                objection_en="Can you guarantee consistent quality and supply volume?",
                objection_ja="品質と供給量を安定して確保できますか。",
                suggested_response_en="Share certifications, batch-testing practice and realistic annual capacity."),
        ])

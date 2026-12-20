"""Handler registry for the v2 engine: task kind → handler, and kind → console display name."""
from __future__ import annotations

from agents.handlers import (
    discovery,
    dossier,
    followup,
    intake,
    market,
    match,
    pricing,
    product,
    proposal,
    qa,
    regulatory,
    report,
    shortlist,
    specsheet,
)
from agents.handlers._common import AGENT_NAMES
from core.runtime import Handler

HANDLERS: dict[str, Handler] = {
    "intake": intake.handle,
    "product": product.handle,
    "regulatory": regulatory.handle,
    "market": market.handle,
    "pricing": pricing.handle,
    "specsheet": specsheet.handle,
    "discovery": discovery.handle,
    "dossier": dossier.handle,
    "match": match.handle,
    "shortlist": shortlist.handle,
    "proposal": proposal.handle,
    "followup": followup.handle,
    "qa": qa.handle,
    "report": report.handle,
}

assert set(HANDLERS) == set(AGENT_NAMES), "every task kind needs a handler and a display name"

__all__ = ["AGENT_NAMES", "HANDLERS"]

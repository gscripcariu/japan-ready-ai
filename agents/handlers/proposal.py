"""Japanese Proposal Writer — first-contact letter (v1 Localization) + simulated objections (v1 BuyerSimulation).

The proposal is always a draft requiring human approval; the platform never sends it. Placeholders 【要確認：…】
and deterministic Japanese-letter checks are attached by the v1 code.
"""
from __future__ import annotations

import logging

from agents.buyer_simulation import BuyerSimulation
from agents.handlers._common import PRIMARY, agent_ctx, company_of, intel_of
from agents.localization import Localization
from core.contracts import HandlerResult, MatchResult, ProspectDossier, SpecSheet, Task
from core.runtime import TaskContext

log = logging.getLogger(__name__)


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    pid = task.params.get("prospect_id") or task.key.split(":", 1)[-1]
    dossier = ctx.artifact("dossier", pid, ProspectDossier)
    match = ctx.artifact("match", pid, MatchResult)
    if dossier is None or match is None:
        raise RuntimeError(f"Dossier or match for {pid} is missing.")
    company, intel = company_of(ctx), intel_of(ctx, PRIMARY)
    actx = agent_ctx(ctx)
    proposal = Localization(actx).run(company, intel, dossier, match)
    try:
        proposal.simulated_objections = BuyerSimulation(actx).run(intel, dossier)
    except Exception as err:  # noqa: BLE001 — a missing rehearsal must not cost us the proposal
        log.warning("Simulation failed for %s: %s", dossier.prospect.name, err)
        ctx.log(f"Objection rehearsal unavailable for {dossier.prospect.name}: {str(err)[:120]}", "warn")
    sheet = ctx.artifact("specsheet", PRIMARY, SpecSheet)
    if sheet:
        open_n = sum(1 for f in sheet.fields if f.status == "to_confirm")
        proposal.cultural_notes.append(
            f"Attach the 商品規格書 for 「{sheet.product_name_ja}」 once its {open_n} 要確認 field(s) are completed.")
    if dossier.prospect.is_illustrative:
        proposal.cultural_notes.insert(0, "Illustrative prospect — practice draft only; do not send.")
    ctx.put("proposal", pid, proposal)
    fails = sum(1 for i in proposal.language_issues if i.level == "fail")
    ctx.log(f"Draft for {proposal.prospect_name}: {len(proposal.placeholders_to_fill)} placeholder(s), "
            f"{len(proposal.language_issues)} language note(s), {len(proposal.simulated_objections)} simulated objection(s).",
            "warn" if fails else "info")
    return HandlerResult(detail=f"{len(proposal.placeholders_to_fill)} placeholders, "
                                f"{len(proposal.language_issues)} language checks — human approval required")

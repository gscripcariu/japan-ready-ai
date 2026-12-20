"""Evidence Auditor — deterministic QA over the whole job, plus the prioritised next actions.

Reuses v1 QualityAssurance (evidence, proposals, simulations, illustrative flags) and v1 next_actions, and adds
v2 checks: regulatory items must link to the curated knowledge base, pricing must be an estimate with real
inputs, and 商品規格書 fields still to confirm are surfaced. No model is asked whether anything is true.
"""
from __future__ import annotations

from agents.handlers._common import PRIMARY, product_keys
from agents.handlers.pricing import PLACEHOLDER_NOTE
from agents.orchestrator import next_actions as v1_next_actions
from agents.quality_assurance import QualityAssurance
from core.contracts import (
    CandidateList,
    CompanyProfile,
    HandlerResult,
    LandedCostScenario,
    MarketEvidence,
    NextAction,
    NextActionList,
    ProductIntelligence,
    Proposal,
    ProspectDossier,
    QAReport,
    RegulatoryChecklist,
    SpecSheet,
    Task,
)
from core.knowledge import all_urls
from core.runtime import TaskContext
from core.schemas import PipelineRun, QACheck


def _overall(checks: list[QACheck]) -> str:
    if any(c.result == "fail" for c in checks):
        return "fail"
    if any(c.result == "flag" for c in checks):
        return "pass_with_flags"
    return "pass"


def v2_checks(company: CompanyProfile | None, keys: list[str], regs: dict[str, RegulatoryChecklist],
              prices: dict[str, LandedCostScenario], sheets: dict[str, SpecSheet],
              intels: dict[str, ProductIntelligence], mock: bool) -> list[QACheck]:
    checks: list[QACheck] = []
    kb_urls = all_urls()
    if mock:
        checks.append(QACheck(target="Run", result="flag",
                              reason="Mock mode — every artifact is illustrative; do not contact or cite anything."))
    if company and company.is_illustrative:
        checks.append(QACheck(target=f"Producer → {company.name}", result="flag",
                              reason="Illustrative producer profile — replace with the real company data."))
    for key in keys:
        name = intels[key].product_name if key in intels else key
        if key not in intels:
            checks.append(QACheck(target=f"Product {key}", result="flag", reason="Product analysis missing."))
        reg = regs.get(key)
        if reg is None:
            checks.append(QACheck(target=f"Regulatory → {name}", result="flag", reason="Regulatory checklist missing."))
        else:
            bad = [i.topic for i in reg.items if i.official_source_url not in kb_urls]
            if bad:
                checks.append(QACheck(target=f"Regulatory → {name}", result="fail",
                                      reason="Source not from the curated knowledge base: " + "; ".join(bad[:3])))
            else:
                checks.append(QACheck(target=f"Regulatory → {name}", result="pass", reason=(
                    f"{len(reg.items)} topics, each linked to an official source from the curated knowledge base; "
                    "all need human verification.")))
        price = prices.get(key)
        if price is None:
            checks.append(QACheck(target=f"Pricing → {name}", result="flag", reason="Pricing scenario missing."))
        elif price.is_estimate is not True or price.shelf_price_jpy <= price.landed_cost_jpy:
            checks.append(QACheck(target=f"Pricing → {name}", result="fail", reason="Pricing scenario is inconsistent."))
        elif any(PLACEHOLDER_NOTE in a for a in price.assumptions):
            checks.append(QACheck(target=f"Pricing → {name}", result="flag",
                                  reason="Uses a placeholder EXW price — enter the real price before discussing numbers."))
        else:
            checks.append(QACheck(target=f"Pricing → {name}", result="pass",
                                  reason="Estimate from the stated EXW price; duty rate still to confirm."))
        sheet = sheets.get(key)
        if sheet is not None:
            open_n = sum(1 for f in sheet.fields if f.status == "to_confirm")
            checks.append(QACheck(target=f"商品規格書 → {name}", result="flag" if open_n else "pass",
                                  reason=f"{open_n} field(s) still 要確認." if open_n else "All fields provided."))
    return checks


def build_next_actions(ctx: TaskContext, company: CompanyProfile | None, keys: list[str],
                       regs: dict[str, RegulatoryChecklist], prices: dict[str, LandedCostScenario],
                       sheets: dict[str, SpecSheet], intels: dict[str, ProductIntelligence],
                       dossiers: list[ProspectDossier], proposals: list[Proposal]) -> list[NextAction]:
    cands = ctx.artifact("candidates", "main", CandidateList)
    run = PipelineRun(project_id=ctx.project.id, mode=ctx.settings.effective_mode,
                      product_intelligence=[intels[PRIMARY]] if PRIMARY in intels else [],
                      candidates=cands.candidates if cands else [], dossiers=dossiers, proposals=proposals)
    actions = v1_next_actions(run)
    if company and company.is_illustrative:
        actions.append(NextAction(priority=1, action="Replace the illustrative producer profile with your real "
                                                     "company and product data."))
    for key in keys:
        name = intels[key].product_name if key in intels else key
        reg = regs.get(key)
        blockers = [i.topic for i in reg.items if i.priority == "blocker"] if reg else []
        if blockers:
            actions.append(NextAction(priority=1, action=(
                f"Confirm {len(blockers)} blocker topic(s) for {name} with an importer or customs broker: "
                + "; ".join(blockers[:3]) + ("…" if len(blockers) > 3 else ""))))
        price = prices.get(key)
        if price and any(PLACEHOLDER_NOTE in a for a in price.assumptions):
            actions.append(NextAction(priority=2, action=f"Enter the real EXW price for {name} — pricing uses a placeholder."))
        if price:
            actions.append(NextAction(priority=3, action=(
                f"Look up the applied import duty (MFN vs EU–Japan EPA) for {name}'s HS code and update the calculator.")))
        sheet = sheets.get(key)
        open_n = sum(1 for f in sheet.fields if f.status == "to_confirm") if sheet else 0
        if open_n:
            actions.append(NextAction(priority=2, action=f"Complete {open_n} 要確認 field(s) of the 商品規格書 for {name}."))
    seen: set[tuple[str, str | None]] = set()
    unique = []
    for a in sorted(actions, key=lambda a: a.priority):
        sig = (a.action, a.related_prospect_id)
        if sig not in seen:
            seen.add(sig)
            unique.append(a)
    return unique


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    company = ctx.artifact("producer_profile", "main", CompanyProfile) or ctx.project.company
    keys = product_keys(company) if company else []
    dossiers = list(ctx.artifacts("dossier", ProspectDossier).values())
    proposals = list(ctx.artifacts("proposal", Proposal).values())
    markets = ctx.artifacts("market", MarketEvidence)
    regs = ctx.artifacts("regulatory", RegulatoryChecklist)
    prices = ctx.artifacts("pricing", LandedCostScenario)
    sheets = ctx.artifacts("specsheet", SpecSheet)
    intels = ctx.artifacts("product_intel", ProductIntelligence)

    combined = MarketEvidence(sector_summary="", channels=[], risks=[],
                              observations=[o for m in markets.values() for o in m.observations]) if markets else None
    v1 = QualityAssurance().run(dossiers, proposals, combined)
    checks = v1.checks + v2_checks(company, keys, regs, prices, sheets, intels, ctx.settings.is_mock)
    report = QAReport(checks=checks, verified_claims=v1.verified_claims, inferred_claims=v1.inferred_claims,
                      unknown_claims=v1.unknown_claims, rejected_claims=v1.rejected_claims, overall=_overall(checks))
    ctx.put("qa", "main", report)
    actions = build_next_actions(ctx, company, keys, regs, prices, sheets, intels, dossiers, proposals)
    ctx.put("next_actions", "main", NextActionList(actions=actions))
    fails = sum(1 for c in checks if c.result == "fail")
    ctx.log(f"QA {report.overall}: {report.verified_claims} verified / {report.unknown_claims} unknown / "
            f"{report.rejected_claims} rejected; {fails} failing check(s); {len(actions)} next action(s).",
            "warn" if fails else "info")
    return HandlerResult(detail=f"QA {report.overall} — {report.verified_claims} verified, {report.unknown_claims} unknown, "
                                f"{report.rejected_claims} rejected")

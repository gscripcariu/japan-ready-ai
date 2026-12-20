"""Report Writer — the Markdown intelligence report, assembled from artifacts only (no model)."""
from __future__ import annotations

from agents.handlers._common import product_keys
from core.contracts import (
    CandidateList,
    CompanyProfile,
    FollowUpPlan,
    HandlerResult,
    LandedCostScenario,
    MarketEvidence,
    MatchResult,
    NextActionList,
    ProductIntelligence,
    Proposal,
    ProspectDossier,
    QAReport,
    RegulatoryChecklist,
    Report,
    Shortlist,
    SpecSheet,
    Task,
)
from core.report import ICON
from core.runtime import TaskContext

BANNER = ("> **ILLUSTRATIVE REPORT.** Generated in mock mode or for an illustrative company. Prospects, sources and "
          "figures are placeholders and must not be contacted, cited or relied on.")


def _c(value: object) -> str:
    """Make a value safe inside a Markdown table cell."""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _yen(v: float) -> str:
    return f"¥{v:,.0f}"


def render(ctx: TaskContext) -> str:
    company = ctx.artifact("producer_profile", "main", CompanyProfile) or ctx.project.company
    keys = product_keys(company) if company else []
    intels = ctx.artifacts("product_intel", ProductIntelligence)
    regs = ctx.artifacts("regulatory", RegulatoryChecklist)
    markets = ctx.artifacts("market", MarketEvidence)
    prices = ctx.artifacts("pricing", LandedCostScenario)
    sheets = ctx.artifacts("specsheet", SpecSheet)
    cands = ctx.artifact("candidates", "main", CandidateList)
    dossiers = ctx.artifacts("dossier", ProspectDossier)
    matches = sorted(ctx.artifacts("match", MatchResult).values(), key=lambda m: -m.score)
    shortlist = ctx.artifact("shortlist", "main", Shortlist)
    proposals = ctx.artifacts("proposal", Proposal)
    followup = ctx.artifact("followup", "main", FollowUpPlan)
    qa = ctx.artifact("qa", "main", QAReport)
    actions = ctx.artifact("next_actions", "main", NextActionList)

    name = company.name if company else "Unknown producer"
    L: list[str] = [f"# Japan-Ready Intelligence Report — {name}", ""]
    if ctx.settings.is_mock or (company and company.is_illustrative):
        L += [BANNER, ""]
    L += [f"Job `{ctx.job.id}` · mode **{ctx.settings.effective_mode}** · {ctx.job.created_at:%Y-%m-%d %H:%M} UTC", ""]

    # 1. Company -----------------------------------------------------------------------------------
    L += ["## 1. Company", ""]
    if company:
        L += [company.description, "", f"- Country: {company.country}", f"- Objective: {company.export_objectives}"]
        if company.website:
            L.append(f"- Website: {company.website}")
        L.append("")

    # 2. Products ----------------------------------------------------------------------------------
    L += ["## 2. Products", ""]
    for key in keys:
        product = company.products[int(key[1:]) - 1]
        L += [f"### {key.upper()} · {product.name}", ""]
        intel = intels.get(key)
        if intel:
            L += [f"**Japan-readiness (internal estimate):** {intel.readiness_score}/100", "",
                  f"**Proposed positioning:** {intel.japan_positioning}", "", "**Gaps to close:**"]
            L += [f"- {g}" for g in intel.readiness_gaps] + [""]
        reg = regs.get(key)
        if reg:
            L += [f"**Regulatory checklist — {reg.category}** (all items need human verification)", "",
                  "| Priority | Topic | Authority | Source |", "|---|---|---|---|"]
            L += [f"| {i.priority} | {_c(i.topic)} | {_c(i.authority)} | [{i.official_source_url}]({i.official_source_url}) |"
                  for i in reg.items]
            L += ["", f"_{reg.disclaimer}_", ""]
        market = markets.get(key)
        if market:
            L += ["**Market evidence**", "", market.sector_summary, ""]
            L += [f"- {ICON[e.status]}: {e.claim}" + (f" ([source]({e.source_url}))" if e.source_url else "")
                  for e in market.observations]
            if market.risks:
                L += ["", "Risks: " + "; ".join(market.risks)]
            L.append("")
        price = prices.get(key)
        if price:
            L += ["**Landed-cost estimate (per unit)**", "", "| Step | JPY | Note |", "|---|---:|---|"]
            L += [f"| {_c(ln.label)} | {ln.jpy_per_unit:,.0f} | {_c(ln.note)} |" for ln in price.lines]
            L += ["", f"Estimated shelf price **{_yen(price.shelf_price_jpy)}** = ×{price.shelf_price_multiple} the EXW "
                      "price. Assumptions:"]
            L += [f"- {a}" for a in price.assumptions] + [""]
        sheet = sheets.get(key)
        if sheet:
            L += [f"**商品規格書 (draft) — {sheet.product_name_ja}**", "", "| 項目 | Field | Value |", "|---|---|---|"]
            L += [f"| {_c(f.label_ja)} | {_c(f.label_en)} | {_c(f.value)} |" for f in sheet.fields]
            L += [""] + [f"- {n}" for n in sheet.notes] + [""]

    # 3. Buyers ------------------------------------------------------------------------------------
    L += ["## 3. Buyers", ""]
    if cands:
        L += [f"{len(cands.candidates)} candidate(s) via **{cands.source or 'n/a'}**.", ""]
    if matches:
        L += ["| # | Prospect | Score | Tier | P | C | M | D | R | E |", "|---|---|---|---|---|---|---|---|---|---|"]
        for i, m in enumerate(matches, 1):
            f = m.factors
            L.append(f"| {i} | {_c(m.prospect_name)} | {m.score} | {m.tier} | {f.product_category_fit.score} | "
                     f"{f.channel_compatibility.score} | {f.market_positioning.score} | {f.distribution_capability.score} | "
                     f"{f.regional_relevance.score} | {f.evidence_quality.score} |")
        L += ["", "_Score = internal prioritisation, not a probability of purchase._", ""]
    if shortlist:
        L += [f"**Shortlist:** {shortlist.rationale}", ""]
    for d in dossiers.values():
        L += [f"### {d.prospect.name}", "", d.summary, ""]
        L += [f"- {ICON[e.status]}: {e.claim}" + (f" — [{e.source_url}]({e.source_url})" if e.source_url else "")
              for e in d.evidence]
        if d.unknowns:
            L += ["", "Open questions: " + "; ".join(d.unknowns)]
        L.append("")

    # 4. Proposals ---------------------------------------------------------------------------------
    L += ["## 4. Japanese proposals (drafts — human approval required, never sent by the platform)", ""]
    order = shortlist.prospect_ids if shortlist else list(proposals)
    for pid in order:
        p = proposals.get(pid)
        if not p:
            continue
        L += [f"### → {p.prospect_name}", "", f"**件名:** {p.subject_ja}", "", "```text", p.body_ja, "```", "",
              f"**English back-translation:** {p.back_translation_en}", ""]
        if p.placeholders_to_fill:
            L += ["**To fill before approval:** " + "; ".join(p.placeholders_to_fill), ""]
        if p.language_issues:
            L += ["**Language checks:**"] + [f"- [{i.level}] {i.message}" for i in p.language_issues] + [""]
        if p.simulated_objections:
            L.append("**AI-simulated objections (not real buyer feedback):**")
            L += [f"- {o.objection_en} → _{o.suggested_response_en}_" for o in p.simulated_objections] + [""]

    # 5. Follow-up ---------------------------------------------------------------------------------
    L += ["## 5. Follow-up plan", ""]
    if followup and followup.steps:
        L += ["| Prospect | Business day | Channel | Step |", "|---|---:|---|---|"]
        L += [f"| {_c(s.prospect_name)} | {s.due_in_business_days} | {s.channel} | {_c(s.step)} |" for s in followup.steps]
        L += [""] + [f"- {pr}" for pr in followup.principles] + [""]
    else:
        L += ["No follow-up plan (no proposals were drafted).", ""]

    # 6. QA ----------------------------------------------------------------------------------------
    L += ["## 6. Quality assurance", ""]
    if qa:
        L += [f"Overall: **{qa.overall}** — {qa.verified_claims} verified, {qa.inferred_claims} inferred, "
              f"{qa.unknown_claims} unknown, {qa.rejected_claims} rejected.", ""]
        L += [f"- [{c.result}] {c.target}: {c.reason}" for c in qa.checks if c.result != "pass"] + [""]
    else:
        L += ["QA did not complete — treat every statement in this report as unverified.", ""]

    # 7. Next actions ------------------------------------------------------------------------------
    L += ["## 7. Recommended next actions", ""]
    L += [f"{i}. (P{a.priority}) {a.action}" for i, a in enumerate(actions.actions if actions else [], 1)]
    return "\n".join(L) + "\n"


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    md = render(ctx)
    ctx.put("report", "main", Report(markdown=md))
    ctx.log(f"Report written ({len(md):,} characters).")
    return HandlerResult(detail=f"{len(md.splitlines())} lines of Markdown")

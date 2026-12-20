"""Exportable intelligence report (Markdown). The UI offers it as a download."""
from __future__ import annotations

from core.schemas import PipelineRun, Project, VerificationStatus

ICON = {
    VerificationStatus.VERIFIED: "✅ Verified",
    VerificationStatus.INFERRED: "🔶 Inferred",
    VerificationStatus.UNKNOWN: "❓ Needs verification",
    VerificationStatus.REJECTED: "⛔ Rejected",
}


def render_markdown(project: Project, run: PipelineRun) -> str:
    c = project.company
    L: list[str] = [f"# Japan-Ready Intelligence Report — {c.name}", ""]
    if run.mode == "mock" or c.is_illustrative:
        L += ["> **ILLUSTRATIVE DEMO REPORT.** Generated in mock mode or for an illustrative company. "
              "Prospects and sources are placeholders and must not be contacted or cited.", ""]
    L += [f"Run `{run.id}` · mode **{run.mode}** · {run.created_at:%Y-%m-%d %H:%M} UTC", ""]

    for pi in run.product_intelligence:
        L += [f"## 1. Product intelligence — {pi.product_name}", "",
              f"**Japan-readiness (internal estimate):** {pi.readiness_score}/100", "",
              f"**Proposed positioning:** {pi.japan_positioning}", "", "**Gaps to close:**"]
        L += [f"- {g}" for g in pi.readiness_gaps]
        L += ["", "**Regulatory topics — require human verification:**"]
        L += [f"- {f.topic} — {f.why_it_matters}" for f in pi.regulatory_flags]
        L.append("")

    if run.market_evidence:
        m = run.market_evidence
        L += ["## 2. Market evidence", "", m.sector_summary, ""]
        L += [f"- {ICON[e.status]}: {e.claim}" + (f" ([source]({e.source_url}))" if e.source_url else "")
              for e in m.observations]
        L.append("")

    L += ["## 3. Ranked prospects", "",
          "| # | Prospect | Score | Tier | P | C | M | D | R | E |", "|---|---|---|---|---|---|---|---|---|---|"]
    for i, mt in enumerate(run.matches, 1):
        f = mt.factors
        L.append(f"| {i} | {mt.prospect_name} | {mt.score} | {mt.tier} | {f.product_category_fit.score} | "
                 f"{f.channel_compatibility.score} | {f.market_positioning.score} | {f.distribution_capability.score} | "
                 f"{f.regional_relevance.score} | {f.evidence_quality.score} |")
    L += ["", "_Score = internal prioritisation, not a probability of purchase._", ""]

    L += ["## 4. Prospect dossiers", ""]
    for d in run.dossiers:
        L += [f"### {d.prospect.name}", "", d.summary, ""]
        L += [f"- {ICON[e.status]}: {e.claim}" + (f" — [{e.source_url}]({e.source_url})" if e.source_url else "")
              for e in d.evidence]
        if d.unknowns:
            L += ["", "Open questions: " + "; ".join(d.unknowns)]
        L.append("")

    L += ["## 5. Japanese proposals (drafts — human approval required)", ""]
    for p in run.proposals:
        L += [f"### → {p.prospect_name}", "", f"**件名:** {p.subject_ja}", "", "```text", p.body_ja, "```", "",
              f"**English back-translation:** {p.back_translation_en}", ""]
        if p.simulated_objections:
            L.append("**AI-simulated objections (not real buyer feedback):**")
            L += [f"- {o.objection_en} → _{o.suggested_response_en}_" for o in p.simulated_objections]
            L.append("")

    if run.qa:
        q = run.qa
        L += ["## 6. Quality assurance", "",
              f"Overall: **{q.overall}** — {q.verified_claims} verified, {q.inferred_claims} inferred, "
              f"{q.unknown_claims} unknown, {q.rejected_claims} rejected.", ""]
    L += ["## 7. Recommended next actions", ""]
    L += [f"{a.priority}. {a.action}" for a in run.next_actions]
    return "\n".join(L) + "\n"

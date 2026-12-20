"""Quality Assurance — checks the whole run. Deterministic by design.

The QA agent does NOT ask a model whether things are true (that would be the
model grading itself). It applies hard rules:
  * every VERIFIED claim must have a source URL and an excerpt;
  * claims marked verified without support are REJECTED;
  * proposals must still carry human-review status and list open placeholders;
  * simulated objections must carry their label;
  * illustrative data must be flagged so no one mistakes it for research.
"""
from __future__ import annotations

from core.schemas import (
    Evidence,
    MarketEvidence,
    Proposal,
    ProspectDossier,
    QACheck,
    QAReport,
    VerificationStatus,
)


class QualityAssurance:
    name = "quality_assurance"

    def run(self, dossiers: list[ProspectDossier], proposals: list[Proposal],
            market: MarketEvidence | None) -> QAReport:
        checks: list[QACheck] = []
        all_evidence: list[Evidence] = []
        if market:
            all_evidence.extend(market.observations)
        for d in dossiers:
            all_evidence.extend(d.evidence)
            if d.prospect.is_illustrative:
                checks.append(QACheck(target=d.prospect.name, result="flag",
                                      reason="Illustrative prospect — not a real company; do not contact."))
            elif not d.prospect.discovery_source_url:
                checks.append(QACheck(target=d.prospect.name, result="fail",
                                      reason="Real prospect without a discovery source — possible hallucination."))

        for e in all_evidence:
            if e.status == VerificationStatus.VERIFIED and not (e.source_url and e.excerpt):
                e.status = VerificationStatus.REJECTED
                e.note = "QA: marked verified without a source URL and excerpt."
                checks.append(QACheck(target=e.claim[:80], result="fail", reason=e.note))

        for p in proposals:
            if p.placeholders_to_fill:
                checks.append(QACheck(target=f"Proposal → {p.prospect_name}", result="flag",
                                      reason=f"{len(p.placeholders_to_fill)} placeholder(s) must be completed by a human."))
            else:
                checks.append(QACheck(target=f"Proposal → {p.prospect_name}", result="pass",
                                      reason="No open placeholders; still requires human approval before sending."))
            for issue in p.language_issues:
                checks.append(QACheck(target=f"Japanese → {p.prospect_name}",
                                      result="fail" if issue.level == "fail" else "flag", reason=issue.message))
            for o in p.simulated_objections:
                if "simulated" not in o.label.lower():
                    checks.append(QACheck(target=f"Simulation → {p.prospect_name}", result="fail",
                                          reason="Simulated objection is missing its label."))

        counts = {s: sum(1 for e in all_evidence if e.status == s) for s in VerificationStatus}
        if any(c.result == "fail" for c in checks):
            overall = "fail"
        elif any(c.result == "flag" for c in checks):
            overall = "pass_with_flags"
        else:
            overall = "pass"
        return QAReport(
            checks=checks,
            verified_claims=counts[VerificationStatus.VERIFIED],
            inferred_claims=counts[VerificationStatus.INFERRED],
            unknown_claims=counts[VerificationStatus.UNKNOWN],
            rejected_claims=counts[VerificationStatus.REJECTED],
            overall=overall,
        )

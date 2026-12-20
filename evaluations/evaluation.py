"""Evaluation harness.

Runs every test profile through the full workflow and scores what a machine can
check. It also prints the HUMAN checklist the founder completes for each case
(Japanese naturalness and commercial sense cannot be judged by a script).

    python -m evaluations.evaluation            # uses JRA_MODE from .env (mock by default)
    python -m evaluations.evaluation --json out.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from agents.base import AgentContext
from agents.orchestrator import Orchestrator
from core.schemas import CompanyProfile, PipelineRun, Project, VerificationStatus

CASES = Path(__file__).with_name("test_cases.json")
JA = re.compile(r"[぀-ヿ一-鿿]")

HUMAN_CHECKLIST = [
    "Does the product analysis make commercial sense?",
    "Are the Japanese prospects genuine companies (open each website)?",
    "Are the source links relevant to each claim?",
    "Does the Japanese read naturally to a native business reader?",
    "Is each recommendation defensible in front of a real buyer?",
]


def auto_checks(run: PipelineRun) -> dict[str, bool]:
    ev = [e for d in run.dossiers for e in d.evidence]
    bodies = [p.body_ja for p in run.proposals]
    ja_ratio = min((len(JA.findall(b)) / max(1, len(b)) for b in bodies), default=0)
    return {
        "completed": run.status == "completed",
        "all_seven_steps_ok": len(run.steps) == 7 and all(s.status == "ok" for s in run.steps),
        "has_ranked_matches": len(run.matches) > 0,
        "three_proposals": len(run.proposals) == 3,
        "proposals_mostly_japanese": ja_ratio > 0.5,
        "every_verified_claim_has_source": all(e.source_url and e.excerpt for e in ev
                                               if e.status == VerificationStatus.VERIFIED),
        "no_rejected_claims": run.qa is not None and run.qa.rejected_claims == 0,
        "real_prospects_have_discovery_source": all(c.is_illustrative or c.discovery_source_url
                                                    for c in run.candidates),
        "simulations_labelled": all(o.label.startswith("AI-simulated")
                                    for p in run.proposals for o in p.simulated_objections),
        "human_review_required": all(p.requires_human_review for p in run.proposals),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="write results to this file")
    args = ap.parse_args()

    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    ctx = AgentContext()
    results, failures = [], 0
    print(f"Mode: {ctx.settings.effective_mode}\n")
    for case in cases:
        run = Orchestrator(ctx).run(Project(company=CompanyProfile.model_validate(case["company"])))
        checks = auto_checks(run)
        passed = sum(checks.values())
        failures += len(checks) - passed
        print(f"[{case['id']:<12}] {passed}/{len(checks)} automatic checks passed"
              + ("" if passed == len(checks) else f"  FAILED: {[k for k, v in checks.items() if not v]}"))
        results.append({"case": case["id"], "checks": checks, "top_match": run.matches[0].prospect_name
                        if run.matches else None, "error": run.error})
    print("\nHuman review checklist (complete for every case before the demo):")
    for q in HUMAN_CHECKLIST:
        print(f"  [ ] {q}")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

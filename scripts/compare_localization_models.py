"""Compare Fireworks models on the Japanese proposals (ticket D3-2).

Runs the workflow once to get dossiers and matches, then asks each model to write the
proposal for the top prospects. Writes a Markdown sheet with the drafts side by side,
the automatic Japanese checks, and an empty 1-5 rating column for the founder.

    python scripts/compare_localization_models.py \
        --models accounts/fireworks/models/model-a accounts/fireworks/models/model-b \
        --out docs/model-comparison.md

Works in mock mode too (all "models" return the template) so you can try the flow for free.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.base import AgentContext  # noqa: E402
from agents.localization import Localization  # noqa: E402
from agents.orchestrator import Orchestrator  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.demo import DEMO_COMPANY  # noqa: E402
from core.schemas import Project  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--out", default="docs/model-comparison.md")
    args = ap.parse_args()

    base = get_settings()
    project = Project(company=DEMO_COMPANY)
    run = Orchestrator(AgentContext(settings=base)).run(project)
    if run.status != "completed":
        print(f"Base run failed: {run.error}")
        return 1
    by_id = {d.prospect.id: d for d in run.dossiers}
    intel = run.product_intelligence[0]

    lines = [f"# Japanese proposal model comparison ({base.effective_mode} mode)", "",
             "Rate each draft 1–5 for naturalness, politeness level and persuasiveness. 4+ is send-ready after edits.", ""]
    for match in run.matches[: args.top]:
        lines += [f"## → {match.prospect_name}", ""]
        for model in args.models:
            s = base.model_copy(update={"fireworks_model_localization": model})
            p = Localization(AgentContext(settings=s)).run(project.company, intel, by_id[match.prospect_id], match)
            checks = "; ".join(f"{i.level}: {i.message}" for i in p.language_issues) or "no automatic issues"
            lines += [f"### Model `{model}`", "", f"**件名:** {p.subject_ja}", "", "```text", p.body_ja, "```", "",
                      f"Automatic checks: {checks}  ", f"Placeholders: {len(p.placeholders_to_fill)}  ",
                      "**Founder rating (1–5):** ____  **Notes:** ____", ""]
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

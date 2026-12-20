"""Write a mock run to apps/web/lib/demo-run.json so the web app works even without the API."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.base import AgentContext  # noqa: E402
from agents.orchestrator import Orchestrator  # noqa: E402
from core.config import Settings  # noqa: E402
from core.demo import DEMO_COMPANY  # noqa: E402
from core.report import render_markdown  # noqa: E402
from core.schemas import Project  # noqa: E402

project = Project(id="prj_demo", company=DEMO_COMPANY)
run = Orchestrator(AgentContext(settings=Settings(jra_mode="mock", search_provider="none"))).run(project)
run.id = "run_demo"
out = Path(__file__).resolve().parents[1] / "apps/web/lib/demo-run.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"project": project.model_dump(mode="json"), "run": run.model_dump(mode="json")},
                          ensure_ascii=False, indent=1), encoding="utf-8")
report = Path(__file__).resolve().parents[1] / "apps/web/public/demo-report.md"
report.parent.mkdir(parents=True, exist_ok=True)
report.write_text(render_markdown(project, run), encoding="utf-8")
print(f"wrote {out} and {report}")

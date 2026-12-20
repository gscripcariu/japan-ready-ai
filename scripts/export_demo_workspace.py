"""Regenerate the offline demo the web app falls back to, from the REAL engine in mock mode.

Writes apps/web/lib/demo-workspace.json (a contracts.Workspace) and apps/web/public/demo-report.md.
    python scripts/export_demo_workspace.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apps.api.workspace import build_workspace  # noqa: E402
from core.config import Settings  # noqa: E402
from core.contracts import Project, Workspace  # noqa: E402
from core.demo import DEMO_COMPANY  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.store import LocalStore  # noqa: E402


def main() -> None:
    from agents.planner import initial_tasks
    from agents.registry import AGENT_NAMES, HANDLERS

    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(jra_mode="mock", search_provider="none", local_store_path=f"{tmp}/s.json")
        store = LocalStore(f"{tmp}/s_v2.json")
        engine = Engine(store, settings, HANDLERS, AGENT_NAMES, initial_tasks)
        project = Project(id="prj_demo", company=DEMO_COMPANY)
        store.save_project(project)
        job = engine.start_job(project)
        job = engine.run_to_completion(job.id)
        assert job.status == "completed", job.error
        ws = build_workspace(store, job.id, 200)
        Workspace.model_validate(ws.model_dump(mode="json"))  # round-trip check
        data = json.loads(ws.model_dump_json())
        # Stable id so the web app can route the offline demo as /w?job=demo
        data["job"]["id"] = "demo"
        (ROOT / "apps/web/lib/demo-workspace.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                                                encoding="utf-8")
        report = store.get_artifact(job.id, "report", "main")
        (ROOT / "apps/web/public/demo-report.md").write_text(report.data["markdown"], encoding="utf-8")
        print(f"demo workspace: {len(data['tasks'])} tasks, {len(data['prospects'])} prospects, "
              f"{len(data['products'])} products, {len(data['events'])} events")


if __name__ == "__main__":
    main()

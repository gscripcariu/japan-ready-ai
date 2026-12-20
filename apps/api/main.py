"""Japan-Ready AI — HTTP API.

Run locally:   uvicorn apps.api.main:app --reload --port 8000
Docs:          http://localhost:8000/docs  (interactive Swagger UI)
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from apps.api.schemas import ApproveProposalRequest, CreateProjectRequest, HealthResponse, RecordResponseRequest
from apps.api.services.pipeline_service import PipelineService
from core.config import get_settings
from core.demo import DEMO_COMPANY
from core.report import render_markdown
from core.repository import get_repository
from core.schemas import BuyerResponse, PipelineRun, Project, Proposal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()
repo = get_repository(settings)
service = PipelineService(repo, settings)

app = FastAPI(
    title="Japan-Ready AI API",
    version="0.1.0",
    description="Evidence-first multi-agent market-entry intelligence: Romanian food → Japanese buyers.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["*"], allow_headers=["*"],
)


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    """Optional shared-secret protection for the public demo (set API_KEY in .env)."""
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


_run_times: deque[float] = deque()
_run_lock = threading.Lock()


def run_budget() -> None:
    """Global cap on new analyses per hour, so a public demo cannot burn the inference budget."""
    limit = settings.max_runs_per_hour
    if limit <= 0:
        return
    now = time.monotonic()
    with _run_lock:
        while _run_times and now - _run_times[0] > 3600:
            _run_times.popleft()
        if len(_run_times) >= limit:
            raise HTTPException(status_code=429, detail=f"Run limit reached ({limit} per hour). Try again later.")
        _run_times.append(now)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    storage = "supabase" if settings.storage_backend == "supabase" and settings.supabase_service_key else "local"
    return HealthResponse(mode=settings.effective_mode, storage=storage, search_provider=settings.search_provider,
                          model=settings.fireworks_model, client_executes=settings.client_executes,
                          live_ready=bool(settings.fireworks_api_key))


@app.post("/projects", response_model=Project, tags=["projects"], dependencies=[Depends(require_key)])
def create_project(req: CreateProjectRequest) -> Project:
    project = Project(company=req.company)
    repo.save_project(project)
    return project


@app.get("/projects", response_model=list[Project], tags=["projects"])
def list_projects() -> list[Project]:
    return repo.list_projects()


@app.get("/projects/{project_id}", response_model=Project, tags=["projects"])
def get_project(project_id: str) -> Project:
    p = repo.get_project(project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


@app.post("/projects/{project_id}/runs", response_model=PipelineRun, tags=["runs"],
          dependencies=[Depends(require_key), Depends(run_budget)])
def start_run(project_id: str, background: BackgroundTasks,
              wait: bool | None = Query(default=None, description="Wait for completion. Default: yes in mock mode, "
                                                                   "no in live mode (poll GET /runs/{id}).")) -> PipelineRun:
    p = repo.get_project(project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    run = service.create_run(p)
    if wait if wait is not None else settings.is_mock:
        return service.execute(p, run)
    if not settings.client_executes:
        background.add_task(service.execute, p, run)
    return run


@app.post("/runs/{run_id}/execute", response_model=PipelineRun, tags=["runs"], dependencies=[Depends(require_key)])
def execute_run(run_id: str) -> PipelineRun:
    """Serverless mode: the browser calls this once and keeps it open while polling GET /runs/{id}."""
    run = repo.get_run(run_id)
    project = repo.get_project(run.project_id) if run else None
    if not run or not project:
        raise HTTPException(404, "Run not found")
    if run.status != "running" or run.steps:
        raise HTTPException(409, "This run has already started or finished.")
    return service.execute(project, run)


@app.get("/projects/{project_id}/runs", response_model=list[PipelineRun], tags=["runs"])
def list_project_runs(project_id: str) -> list[PipelineRun]:
    p = repo.get_project(project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    return [r for r in (repo.get_run(rid) for rid in reversed(p.run_ids)) if r]


@app.get("/runs/{run_id}", response_model=PipelineRun, tags=["runs"])
def get_run(run_id: str) -> PipelineRun:
    r = repo.get_run(run_id)
    if not r:
        raise HTTPException(404, "Run not found")
    return r


@app.get("/runs/{run_id}/ranking", tags=["runs"])
def get_ranking(run_id: str) -> list[dict]:
    r = repo.get_run(run_id)
    if not r:
        raise HTTPException(404, "Run not found")
    return service.ranking(r)


@app.get("/runs/{run_id}/report.md", response_class=PlainTextResponse, tags=["runs"])
def get_report(run_id: str) -> str:
    r = repo.get_run(run_id)
    p = repo.get_project(r.project_id) if r else None
    if not r or not p:
        raise HTTPException(404, "Run not found")
    return render_markdown(p, r)


@app.post("/proposals/{proposal_id}/approve", response_model=Proposal, tags=["engagement"],
          dependencies=[Depends(require_key)])
def approve_proposal(proposal_id: str, req: ApproveProposalRequest) -> Proposal:
    try:
        return service.approve(proposal_id, req.subject_ja, req.body_ja)
    except KeyError as err:
        raise HTTPException(404, "Proposal not found") from err
    except ValueError as err:
        raise HTTPException(422, str(err)) from err


@app.post("/proposals/{proposal_id}/response", response_model=BuyerResponse, tags=["learning-loop"],
          dependencies=[Depends(require_key)])
def record_response(proposal_id: str, req: RecordResponseRequest) -> BuyerResponse:
    try:
        return service.record_response(proposal_id, req.outcome, req.notes)
    except KeyError as err:
        raise HTTPException(404, "Proposal not found") from err
    except ValueError as err:
        raise HTTPException(422, str(err)) from err


@app.post("/demo", response_model=PipelineRun, tags=["demo"], dependencies=[Depends(require_key), Depends(run_budget)])
def run_demo(background: BackgroundTasks, wait: bool | None = None) -> PipelineRun:
    """One click: create the illustrative demo company and run the full workflow."""
    project = Project(company=DEMO_COMPANY)
    repo.save_project(project)
    run = service.create_run(project)
    if wait if wait is not None else settings.is_mock:
        return service.execute(project, run)
    if not settings.client_executes:
        background.add_task(service.execute, project, run)
    return run

"""Japan-Ready OS v2 — HTTP API (docs/v2/CONTRACTS.md §4).

Run locally:   uvicorn apps.api.main:app --reload --port 8000
Docs:          http://localhost:8000/docs
Hosting:       mounted at /api by api/index.py (Vercel) and server.py (container).

Execution model
  * ``CLIENT_EXECUTES=false`` (container/local): creating a job starts a daemon thread that drives the engine.
  * ``CLIENT_EXECUTES=true``  (serverless): the browser drives the job with ``POST /jobs/{id}/tick``.
Either way the UI polls ``GET /jobs/{id}/workspace``. Claims are atomic, so both drivers may overlap safely.

The engine and its agents are resolved lazily (``get_engine``) so this module imports even when the agents
package is unavailable; tests inject their own engine through :func:`configure`.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from apps.api.schemas import ApproveProposalRequest, HealthResponse, RecordResponseRequest
from apps.api.workspace import ProposalNotFound, ProposalRuleError, approve_proposal, build_workspace, record_response
from core.config import Settings, get_settings
from core.contracts import (
    BuyerResponse,
    CopilotAnswer,
    CopilotRequest,
    Event,
    Job,
    LandedCostInput,
    LandedCostScenario,
    Project,
    ProjectCreate,
    Proposal,
    Report,
    Workspace,
)
from core.demo import DEMO_COMPANY
from core.store import Store, StoreError, get_store

if TYPE_CHECKING:
    from core.engine import Engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("jra.api")

API_VERSION = "2"
TICK_MAX_PARALLEL = 4

settings: Settings = get_settings()
_store: Store | None = None
_engine: Engine | None = None
engine_override: Engine | None = None  # tests / integrator: force a specific engine
_engine_lock = threading.Lock()

app = FastAPI(
    title="Japan-Ready OS API",
    version="2.0.0",
    description="Durable multi-agent market-entry workspace: Romanian premium food → Japanese buyers. "
                "Evidence-first; the platform never sends messages.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["*"], allow_headers=["*"],
)


# =============================================================================
# Wiring
# =============================================================================
def configure(*, settings_: Settings | None = None, store: Store | None = None, engine: Engine | None = None) -> None:
    """Replace the module's settings/store/engine (tests, scripts). Resets the hourly run budget."""
    global settings, _store, _engine, engine_override
    if settings_ is not None:
        settings = settings_
    if store is not None:
        _store = store
    _engine = None
    engine_override = engine
    with _run_lock:
        _run_times.clear()


def get_store_instance() -> Store:
    global _store
    if _store is None:
        _store = get_store(settings)
    return _store


def get_engine() -> Engine:
    """The engine wired to the real agents (agents.registry / agents.planner), built once and cached."""
    global _engine
    if engine_override is not None:
        return engine_override
    with _engine_lock:
        if _engine is None:
            try:
                from agents.planner import initial_tasks
                from agents.registry import AGENT_NAMES, HANDLERS
            except ImportError as err:
                log.error("Agents are not available: %s", err)
                raise HTTPException(503, "The agent runtime is not installed on this server.") from err
            from core.engine import Engine
            _engine = Engine(get_store_instance(), settings, HANDLERS, AGENT_NAMES, initial_tasks)
        return _engine


@app.exception_handler(StoreError)
async def _store_error(_: Request, exc: StoreError) -> JSONResponse:
    log.error("Storage error: %s", exc)
    return JSONResponse(status_code=503, content={"detail": "Storage is temporarily unavailable."})


# =============================================================================
# Security helpers (kept from v1)
# =============================================================================
def require_key(x_api_key: str | None = Header(default=None)) -> None:
    """Optional shared-secret protection for write endpoints (set API_KEY)."""
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


_run_times: deque[float] = deque()
_run_lock = threading.Lock()


def run_budget() -> None:
    """Global cap on new jobs per hour, so a public demo cannot burn the inference budget."""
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


# =============================================================================
# Helpers
# =============================================================================
def _job_or_404(job_id: str) -> Job:
    job = get_store_instance().get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _project_or_404(project_id: str) -> Project:
    project = get_store_instance().get_project(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


def _normalise_url(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    url = raw.strip()
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or "." not in (parsed.hostname or "") or " " in url:
        raise HTTPException(400, f"website_url is not a valid http(s) URL: {raw!r}")
    return url


def _run_in_background(engine: Engine, job_id: str) -> None:
    def target() -> None:
        try:
            engine.run_to_completion(job_id)
        except Exception:  # pragma: no cover - logged; the job record keeps its last state
            log.exception("Background job %s crashed", job_id)

    threading.Thread(target=target, name=f"jra-job-{job_id}", daemon=True).start()


def _launch(project: Project) -> Job:
    engine = get_engine()
    job = engine.start_job(project)
    if not settings.client_executes:
        _run_in_background(engine, job.id)
    return job


# =============================================================================
# System
# =============================================================================
@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    storage = "supabase" if settings.storage_backend == "supabase" and settings.supabase_url \
        and settings.supabase_service_key else "local"
    return HealthResponse(mode=settings.effective_mode, storage=storage, model=settings.fireworks_model,
                          client_executes=settings.client_executes, live_ready=bool(settings.fireworks_api_key))


@app.get("/llm/models", tags=["system"])
def llm_models() -> dict:
    """Diagnostics: which Fireworks chat models this deployment's key can call, and which one
    the app would fall back to. Returns model names only, never the key."""
    from integrations.fireworks import _resolved_models, list_available_models, pick_fallback_model

    if not settings.fireworks_api_key:
        return {"configured": settings.fireworks_model, "available": [], "note": "FIREWORKS_API_KEY not set"}
    try:
        available = list_available_models(settings)
    except Exception as err:  # surface the reason, not a 500
        return {"configured": settings.fireworks_model, "error": f"{type(err).__name__}: {str(err)[:200]}"}
    return {
        "configured": settings.fireworks_model,
        "configured_available": settings.fireworks_model in available,
        "fallback": pick_fallback_model(available, exclude=settings.fireworks_model),
        "resolved": dict(_resolved_models),
        "available": available,
    }


@app.get("/llm/ping", tags=["system"])
def llm_ping(model: str = "", json_schema: bool = True) -> dict:
    """Diagnostics: one tiny chat call (about 20 tokens) to see Fireworks' raw answer for a model.
    Returns the HTTP status and the start of the response body, never the key."""
    import httpx

    if not settings.fireworks_api_key:
        return {"error": "FIREWORKS_API_KEY not set"}
    m = model or settings.fireworks_model
    payload: dict = {"model": m, "max_tokens": 20, "temperature": 0,
                     "messages": [{"role": "user", "content": 'Reply with {"ok": true}'}]}
    if json_schema:
        payload["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "Ping", "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}},
                                       "required": ["ok"]}}}
    try:
        with httpx.Client(base_url=settings.fireworks_base_url, timeout=60) as c:
            r = c.post("/chat/completions", json=payload,
                       headers={"Authorization": f"Bearer {settings.fireworks_api_key}"})
        return {"model": m, "json_schema": json_schema, "status": r.status_code, "body": r.text[:500]}
    except Exception as err:
        return {"model": m, "error": f"{type(err).__name__}: {str(err)[:200]}"}


# =============================================================================
# Projects
# =============================================================================
@app.post("/projects", response_model=Project, status_code=200, tags=["projects"], dependencies=[Depends(require_key)])
def create_project(req: ProjectCreate) -> Project:
    website_url = _normalise_url(req.website_url)
    if not (req.company and req.company.products) and not website_url:
        raise HTTPException(400, "Provide company.products or a website_url for the Intake agent to read.")
    project = Project(company=req.company, website_url=website_url, settings=req.settings)
    get_store_instance().save_project(project)
    return project


@app.get("/projects", response_model=list[Project], tags=["projects"])
def list_projects() -> list[Project]:
    return get_store_instance().list_projects()


@app.get("/projects/{project_id}", response_model=Project, tags=["projects"])
def get_project(project_id: str) -> Project:
    return _project_or_404(project_id)


# =============================================================================
# Jobs
# =============================================================================
@app.post("/projects/{project_id}/jobs", response_model=Job, tags=["jobs"], dependencies=[Depends(require_key)])
def create_job(project_id: str) -> Job:
    project = _project_or_404(project_id)
    run_budget()
    return _launch(project)


@app.post("/jobs/{job_id}/tick", response_model=Job, tags=["jobs"], dependencies=[Depends(require_key)])
def tick_job(job_id: str, budget: float = Query(default=40, ge=1, le=300,
                                                description="Seconds during which new tasks may start.")) -> Job:
    _job_or_404(job_id)
    return get_engine().tick(job_id, budget_s=budget, max_parallel=TICK_MAX_PARALLEL)


@app.get("/jobs/{job_id}", response_model=Job, tags=["jobs"])
def get_job(job_id: str) -> Job:
    return _job_or_404(job_id)


@app.get("/jobs/{job_id}/workspace", response_model=Workspace, tags=["jobs"])
def get_workspace(job_id: str, events: int = Query(default=200, ge=0, le=200)) -> Workspace:
    try:
        return build_workspace(get_store_instance(), job_id, events_limit=events)
    except KeyError as err:
        raise HTTPException(404, "Job not found") from err


@app.get("/jobs/{job_id}/events", response_model=list[Event], tags=["jobs"])
def get_events(job_id: str, after: int = Query(default=0, ge=0),
               limit: int = Query(default=500, ge=1, le=500)) -> list[Event]:
    _job_or_404(job_id)
    return get_store_instance().list_events(job_id, after_seq=after, limit=limit)


@app.get("/jobs/{job_id}/report.md", response_class=PlainTextResponse, tags=["jobs"])
def get_report(job_id: str) -> PlainTextResponse:
    _job_or_404(job_id)
    artifact = get_store_instance().get_artifact(job_id, "report", "main")
    if artifact is None:
        raise HTTPException(404, "The report is not ready yet.")
    report = Report.model_validate(artifact.data)
    return PlainTextResponse(report.markdown, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'inline; filename="japan-ready-{job_id}.md"'})


@app.post("/jobs/{job_id}/copilot", response_model=CopilotAnswer, tags=["jobs"], dependencies=[Depends(require_key)])
def ask_copilot(job_id: str, req: CopilotRequest) -> CopilotAnswer:
    _job_or_404(job_id)
    try:
        from agents.copilot import answer
    except ImportError as err:
        raise HTTPException(503, "The copilot is not installed on this server.") from err
    try:
        return answer(get_store_instance(), settings, job_id, req.question)
    except HTTPException:
        raise
    except Exception as err:
        log.exception("Copilot failed for job %s", job_id)
        raise HTTPException(502, "The copilot could not answer right now.") from err


# =============================================================================
# Pricing (deterministic, read-only)
# =============================================================================
@app.post("/pricing/calculate", response_model=LandedCostScenario, tags=["pricing"])
def calculate_pricing(inp: LandedCostInput,
                      product_name: str = Query(default="Product", min_length=1, max_length=200)) -> LandedCostScenario:
    try:
        from core.pricing import calculate
    except ImportError as err:
        raise HTTPException(503, "The pricing model is not installed on this server.") from err
    try:
        return calculate(inp, product_name)
    except ValueError as err:  # e.g. margins of 95 % or more make the price undefined
        raise HTTPException(422, str(err)) from err


# =============================================================================
# Human-in-the-loop
# =============================================================================
@app.post("/jobs/{job_id}/proposals/{prospect_id}/approve", response_model=Proposal, tags=["engagement"],
          dependencies=[Depends(require_key)])
def approve(job_id: str, prospect_id: str, req: ApproveProposalRequest) -> Proposal:
    try:
        return approve_proposal(get_store_instance(), job_id, prospect_id, req.approved_by, req.subject_ja, req.body_ja)
    except ProposalNotFound as err:
        raise HTTPException(404, str(err.args[0]) if err.args else "Proposal not found") from err
    except ProposalRuleError as err:
        raise HTTPException(422, str(err)) from err


@app.post("/jobs/{job_id}/proposals/{prospect_id}/response", response_model=BuyerResponse, tags=["learning-loop"],
          dependencies=[Depends(require_key)])
def response(job_id: str, prospect_id: str, req: RecordResponseRequest) -> BuyerResponse:
    try:
        return record_response(get_store_instance(), job_id, prospect_id, req.outcome, req.notes)
    except ProposalNotFound as err:
        raise HTTPException(404, str(err.args[0]) if err.args else "Proposal not found") from err
    except ProposalRuleError as err:
        raise HTTPException(422, str(err)) from err


# =============================================================================
# Demo
# =============================================================================
@app.post("/demo", response_model=Job, tags=["demo"], dependencies=[Depends(require_key)])
def run_demo() -> Job:
    """One click: the illustrative demo producer (core/demo.py) and a full job. Instant in mock mode."""
    run_budget()
    store = get_store_instance()
    project = Project(company=DEMO_COMPANY.model_copy(deep=True))
    store.save_project(project)
    engine = get_engine()
    job = engine.start_job(project)
    if settings.is_mock:
        return engine.run_to_completion(job.id, max_seconds=120)
    if not settings.client_executes:
        _run_in_background(engine, job.id)
    return store.get_job(job.id) or job


__all__ = ["app", "configure", "get_engine", "get_store_instance", "require_key", "run_budget"]

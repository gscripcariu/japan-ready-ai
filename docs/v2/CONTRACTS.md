# Japan-Ready OS v2 — Build Contracts

Source of truth for models: `core/contracts.py` (data) and `core/runtime.py` (handler interface).
v1 building blocks in `core/schemas.py`, `core/scoring.py`, `core/japanese_checks.py`, `integrations/*` are
**reused**. Product rules in `CLAUDE.md` are non-negotiable.

## 0. Ownership (parallel teams, disjoint directories)

| Team | Owns (may create/edit) | Must not edit |
|---|---|---|
| **A — Engine, store, API** | `core/engine.py`, `core/store.py`, `apps/api/**`, `api/index.py`, `server.py`, `database/migrations/002_*.sql`, `tests/v2/test_engine*.py`, `tests/v2/test_store*.py`, `tests/v2/test_api*.py` | `agents/`, `apps/web/`, `core/contracts.py`, `core/runtime.py` |
| **B — Intelligence** | `agents/**` (new v2 modules + `agents/registry.py`, `agents/planner.py`), `core/knowledge/**`, `core/pricing.py`, `tests/v2/test_agents*.py`, `tests/v2/test_pricing*.py`, `tests/v2/test_knowledge*.py` | `core/engine.py`, `core/store.py`, `apps/` |
| **C — Web app** | `apps/web/**` | everything else |
| Integrator | contracts, glue, docs, e2e | — |

Teams A and B must not depend on each other's unfinished code: A tests the engine with **fake handlers**;
B tests handlers with a **fake TaskContext** (`tests/v2/fakes.py`, owned by B). The integrator connects them.

## 1. Task graph (DAG) — kinds, dependencies, who creates what

| Kind | Key | Deps | Created by | Handler writes | Notes |
|---|---|---|---|---|---|
| `intake` | `intake` | — | planner | `producer_profile/main` | If `project.website_url`: fetch site (multi-page), extract company + products (model in live, deterministic in mock). Merges with `project.company` if given (given data wins). Creates per-product tasks below. |
| `product` | `product:pN` | `intake` | intake | `product_intel/pN` | Japan-readiness per product |
| `regulatory` | `regulatory:pN` | `product:pN` | intake | `regulatory/pN` | Curated knowledge base (`core/knowledge/`) by category + model mapping in live mode. Every item carries an official URL **from the curated KB only**. |
| `market` | `market:pN` | `product:pN` | intake | `market/pN` | v1 MarketResearcher logic |
| `pricing` | `pricing:pN` | `product:pN` | intake | `pricing/pN` | Deterministic landed-cost model (`core/pricing.py`), inputs from product + settings.fx_eur_jpy |
| `specsheet` | `specsheet:pN` | `product:pN`, `regulatory:pN` | intake | `specsheet/pN` | 商品規格書 draft; unknown values = `to_confirm` |
| `discovery` | `discovery` | `product:p1` | intake | `candidates/main` | Grounded discovery (v1). Creates `dossier:*`, `match:*`, `shortlist`. |
| `dossier` | `dossier:<prospect_id>` | `discovery` | discovery | `dossier/<id>` | Multi-page research + excerpt verification. Never raises for unreachable sites (writes honest unreachable dossier). |
| `match` | `match:<prospect_id>` | `dossier:<id>`, `product:p1` | discovery | `match/<id>` | v1 scoring incl. unverified cap |
| `shortlist` | `shortlist` | all `match:*` | discovery | `shortlist/main` | `tolerate_failed_deps=True`. Top `settings.top_proposals`. Creates `proposal:*`, `followup`, `qa`, `report`. |
| `proposal` | `proposal:<id>` | `shortlist`, `specsheet:p1` | shortlist | `proposal/<id>` | Japanese letter + checks + simulated objections |
| `followup` | `followup` | all `proposal:*` | shortlist | `followup/main` | Business-day cadence per prospect |
| `qa` | `qa` | every other task except `report` | shortlist | `qa/main`, `next_actions/main` | `tolerate_failed_deps=True`; deterministic |
| `report` | `report` | `qa` | shortlist | `report/main` | Markdown intelligence report |

`agents/planner.py` exposes `initial_tasks(project) -> list[TaskSpec]` (returns only `intake`).
`agents/registry.py` exposes `HANDLERS: dict[str, Handler]` and `AGENT_NAMES: dict[str, str]`
(kind → display name, e.g. `"dossier": "Buyer Intelligence"`).

## 2. Store (`core/store.py`, Team A)

```python
class Store(Protocol):
    # projects
    def save_project(self, p: Project) -> None
    def get_project(self, project_id: str) -> Project | None
    def list_projects(self) -> list[Project]
    # jobs
    def save_job(self, j: Job) -> None
    def get_job(self, job_id: str) -> Job | None
    # tasks
    def add_tasks(self, job_id: str, specs: list[TaskSpec]) -> list[Task]      # ignores keys that already exist
    def list_tasks(self, job_id: str) -> list[Task]
    def claim_task(self, job_id: str, key: str, lease_s: int) -> Task | None    # ATOMIC: pending (or expired lease) → running
    def finish_task(self, task: Task) -> None                                     # persist final status/detail/error
    # artifacts
    def put_artifact(self, a: Artifact) -> None                                   # upsert on (job_id, kind, key)
    def get_artifact(self, job_id: str, kind: str, key: str) -> Artifact | None
    def list_artifacts(self, job_id: str, kind: str | None = None) -> list[Artifact]
    # events
    def append_event(self, e: Event) -> Event                                     # assigns seq
    def list_events(self, job_id: str, after_seq: int = 0, limit: int = 500) -> list[Event]
```

Implementations: `LocalStore` (one JSON file, process lock, atomic replace) and `SupabaseStore` (PostgREST,
service key, server-side only; atomic claim = `PATCH tasks?job_id=eq.J&key=eq.K&status=eq.pending` with
`Prefer: return=representation`; a returned row means the claim succeeded). `get_store(settings)` picks Supabase
when `STORAGE_BACKEND=supabase` **and** a service key exists, else Local.
Migration `database/migrations/002_v2_engine.sql`: tables `v2_projects`, `v2_jobs`, `v2_tasks` (pk job_id+key),
`v2_artifacts` (pk job_id+kind+key), `v2_events` (job_id, seq), `jsonb` bodies, RLS enabled, no public policies.

## 3. Engine (`core/engine.py`, Team A)

```python
class Engine:
    def __init__(self, store: Store, settings: Settings, handlers: dict[str, Handler],
                 agent_names: dict[str, str], planner: Callable[[Project], list[TaskSpec]],
                 context_factory: Callable[[Project, Job], tuple[LLMClient, SearchAdapter, SourceFetcher]] | None = None)
    def start_job(self, project: Project) -> Job                 # creates job + planner tasks, status queued
    def tick(self, job_id: str, budget_s: float = 40, max_parallel: int = 4) -> Job
    def run_to_completion(self, job_id: str, max_seconds: float = 900) -> Job
```

`tick` semantics: repeatedly find **ready** tasks (pending/expired-lease, all deps terminal; deps must be `done`
unless `tolerate_failed_deps`; otherwise mark `skipped`), claim up to `max_parallel`, run them in a thread pool
with a fresh `TaskContext` each, persist artifacts/events/new tasks, retry failures up to `max_attempts`, update
`job.progress` and `job.status`, and stop when nothing is ready or `budget_s` is spent. Safe to call concurrently
(claims are atomic). Every task start/finish/failure emits an Event with the agent display name. Model telemetry
for a task (from `ctx.llm.calls`) is stored as artifact `telemetry/<task key>`.

## 4. HTTP API (Team A) — mounted at `/api` in hosting (`api/index.py`, `server.py`)

| Method | Path | Body → Response |
|---|---|---|
| GET | `/health` | `{status, mode, storage, model, client_executes, live_ready, version: "2"}` |
| POST | `/projects` | `ProjectCreate` → `Project` (400 if neither company.products nor website_url) |
| GET | `/projects` | → `list[Project]` |
| GET | `/projects/{id}` | → `Project` |
| POST | `/projects/{id}/jobs` | → `Job` (starts in background when `client_executes=false`) |
| POST | `/jobs/{id}/tick?budget=40` | → `Job` (serverless driver; browser calls until completed/failed) |
| GET | `/jobs/{id}` | → `Job` |
| GET | `/jobs/{id}/workspace?events=200` | → `Workspace` (THE endpoint the UI renders) |
| GET | `/jobs/{id}/events?after=0` | → `list[Event]` |
| GET | `/jobs/{id}/report.md` | → text/markdown |
| POST | `/jobs/{id}/copilot` | `CopilotRequest` → `CopilotAnswer` (calls `agents.copilot.answer(store, settings, job_id, question)`) |
| POST | `/pricing/calculate` | `LandedCostInput` (+ `product_name` query) → `LandedCostScenario` (calls `core.pricing.calculate`) |
| POST | `/jobs/{id}/proposals/{prospect_id}/approve` | `{approved_by, subject_ja?, body_ja?}` → `Proposal` (422 if 【要確認】 remain or a language check fails) |
| POST | `/jobs/{id}/proposals/{prospect_id}/response` | `{outcome, notes}` → `BuyerResponse` (422 unless approved) |
| POST | `/demo` | → `Job` for the illustrative demo project (`core/demo.py`) |

Write endpoints honour `API_KEY` (`X-API-Key`) and `MAX_RUNS_PER_HOUR` (jobs only). Workspace assembly lives
in `apps/api/workspace.py` (Team A) and must follow `Workspace` exactly: prospects sorted by adjusted score;
stage = `declined/replied/sent/approved` from proposal status, else `proposal_drafted` if proposal exists,
`qualified` if match tier ≠ review, `researched` if dossier, else `discovered`.

## 5. Web app (Team C) — static-export Next.js, same-origin `/api`

Pages (query-string routing, static export compatible):
`/` projects home + "Start" · `/new` onboarding (website URL **or** manual products; settings) ·
`/w?job=` workspace with tabs: **Overview** (KPIs, next actions, QA) · **Agents** (live DAG console: tasks by
status, event stream, durations, telemetry) · **Products** (per product: readiness, regulatory checklist with
official links, market, pricing calculator with editable inputs → `/pricing/calculate`, 商品規格書 viewer with
print button) · **Buyers** (kanban by stage + ranked table; dossier drawer with evidence trail and factor
breakdown) · **Proposals** (Japanese letter editor with 【要確認】 highlighting, language checks, back-translation,
cultural notes, simulated objections, approve / record response) · **Follow-up** (timeline) ·
**Copilot** (chat with citations) · **Report** (rendered markdown + download).
Driver: while `job.status` is queued/running, call `POST /jobs/{id}/tick` in a loop **if** `/health`
says `client_executes`, and poll `/jobs/{id}/workspace` every 2 s either way. Offline fallback: bundled
`lib/demo-workspace.json` (a `Workspace`), clearly labelled illustrative. Design language: v1 (washi off-white,
sumi charcoal, shu vermilion, quiet grid), polished, responsive, accessible.

## 6. Mock mode

Everything runs offline with `JRA_MODE=mock`: illustrative prospects (no websites), deterministic artifacts,
clearly labelled. Live mode: Fireworks JSON-schema calls (`integrations/fireworks.py`), seed list + search,
multi-page fetching. A full mock job must complete in < 5 s.

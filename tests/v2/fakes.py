"""Test doubles for v2 handlers (owned by Team B).

* ``FakeStore``   — in-memory artifacts with the Store methods the copilot uses (list_artifacts / get_artifact).
* ``make_ctx``    — a real ``TaskContext`` wired to a FakeStore, so handlers run exactly as under the engine.
* ``run_dag``     — a tiny sequential DAG executor with the engine's readiness semantics (deps terminal; a failed
                    or skipped dep skips the task unless ``tolerate_failed_deps``), used to run ALL handlers.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.config import Settings
from core.contracts import Artifact, Event, Job, Project, Task, TaskSpec
from core.runtime import Handler, TaskContext
from integrations.fireworks import LLMClient
from integrations.search import NoSearch, SearchAdapter
from integrations.sources import SourceFetcher


@dataclass
class FakeStore:
    artifacts: dict[tuple[str, str, str], Artifact] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)

    def put_artifact(self, a: Artifact) -> None:
        self.artifacts[(a.job_id, a.kind, a.key)] = a

    def get_artifact(self, job_id: str, kind: str, key: str) -> Artifact | None:
        return self.artifacts.get((job_id, kind, key))

    def list_artifacts(self, job_id: str, kind: str | None = None) -> list[Artifact]:
        return [a for (j, k, _), a in self.artifacts.items() if j == job_id and (kind is None or k == kind)]

    def kinds(self, job_id: str) -> set[str]:
        return {k for (j, k, _) in self.artifacts if j == job_id}


def make_ctx(store: FakeStore, settings: Settings, project: Project, job: Job, *, llm: LLMClient | None = None,
             search: SearchAdapter | None = None, fetcher: SourceFetcher | None = None,
             agent: str = "", task_key: str = "") -> TaskContext:
    def _put(kind: str, key: str, data: dict) -> None:
        store.put_artifact(Artifact(job_id=job.id, kind=kind, key=key, data=data))

    def _log(message: str, level: str) -> None:
        store.events.append(Event(job_id=job.id, seq=len(store.events) + 1, level=level, agent=agent,
                                  task_key=task_key, message=message))

    return TaskContext(
        settings=settings, project=project, job=job,
        llm=llm or LLMClient(settings), search=search or NoSearch(), fetcher=fetcher or SourceFetcher(settings),
        _get=lambda kind, key: store.get_artifact(job.id, kind, key),
        _list=lambda kind: store.list_artifacts(job.id, kind),
        _put=_put, _log=_log, agent=agent, task_key=task_key,
    )


@dataclass
class DagRun:
    store: FakeStore
    job: Job
    tasks: dict[str, Task]
    errors: dict[str, str]
    llm: LLMClient

    def status(self, key: str) -> str:
        return self.tasks[key].status


def run_dag(handlers: dict[str, Handler], planner, project: Project, settings: Settings, *,
            llm: LLMClient | None = None, search: SearchAdapter | None = None, fetcher: SourceFetcher | None = None,
            store: FakeStore | None = None, max_steps: int = 500) -> DagRun:
    store = store or FakeStore()
    job = Job(project_id=project.id, mode=settings.effective_mode)
    llm = llm or LLMClient(settings)
    tasks: dict[str, Task] = {}
    errors: dict[str, str] = {}

    def add(specs: list[TaskSpec]) -> None:
        for s in specs:
            if s.key not in tasks:  # the store ignores keys that already exist
                tasks[s.key] = Task(job_id=job.id, **s.model_dump())

    add(planner(project))
    for _ in range(max_steps):
        progressed = False
        for t in list(tasks.values()):
            if t.status != "pending":
                continue
            deps = [tasks.get(d) for d in t.deps]
            if any(d is None or d.status in ("pending", "running") for d in deps):
                continue
            if not t.tolerate_failed_deps and any(d.status != "done" for d in deps):
                t.status, progressed = "skipped", True
                continue
            ctx = make_ctx(store, settings, project, job, llm=llm, search=search, fetcher=fetcher,
                           agent=t.agent, task_key=t.key)
            try:
                result = handlers[t.kind](ctx, t)
            except Exception as err:  # noqa: BLE001 — record like the engine does
                t.status, t.error = "failed", str(err)
                errors[t.key] = str(err)
            else:
                t.status, t.detail = "done", result.detail
                add(result.new_tasks)
            progressed = True
        if not progressed:
            break
    return DagRun(store=store, job=job, tasks=tasks, errors=errors, llm=llm)

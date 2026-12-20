"""v2 durable task engine (see docs/v2/CONTRACTS.md §3).

A Job is a DAG of Tasks persisted in a :class:`core.store.Store`. ``tick`` is the only scheduler: it finds ready
tasks, claims them atomically (with a lease), runs them in a thread pool with a fresh
:class:`core.runtime.TaskContext` each, persists results and returns. Because all coordination goes through the
store, ``tick`` is safe to call from several threads, processes or serverless invocations at once:

* background mode — one daemon thread calls :meth:`Engine.run_to_completion`;
* serverless mode  — the browser calls ``POST /jobs/{id}/tick`` in a loop.

Dependency rules for a pending task
    * every dependency terminal and ``done``            → ready
    * every dependency terminal, some failed/skipped    → ready if ``tolerate_failed_deps`` else ``skipped``
    * a dependency still pending/running                → wait
    * a dependency that does not exist (and nothing in the job can still create it) → ``skipped``

Failures are retried until ``task.max_attempts``. A worker that dies leaves an expired lease, which makes the task
claimable again (counting as an attempt). The job fails only when a *core* task (intake, product:p1, discovery)
ends failed or skipped; any other failure degrades the result but the job completes.
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import TYPE_CHECKING, Any

from core.config import Settings
from core.contracts import Artifact, Event, Job, JobProgress, Project, Task, TaskSpec, TelemetryLog
from core.runtime import Handler, TaskContext
from core.schemas import utcnow
from core.store import TERMINAL_TASK_STATUSES, Store

if TYPE_CHECKING:
    from integrations.fireworks import LLMClient
    from integrations.search import SearchAdapter
    from integrations.sources import SourceFetcher

log = logging.getLogger(__name__)

ContextFactory = Callable[[Project, Job], "tuple[LLMClient, SearchAdapter, SourceFetcher]"]
Planner = Callable[[Project], list[TaskSpec]]

CORE_TASKS: tuple[str, ...] = ("intake", "product:p1", "discovery")
DEFAULT_LEASE_S = 300
_LEVELS = {"info": "info", "warn": "warn", "warning": "warn", "error": "error", "critical": "error"}


def default_context_factory(settings: Settings) -> ContextFactory:
    """Fresh model client, search adapter and fetcher per task (LLM telemetry is therefore per task)."""

    def factory(project: Project, job: Job):
        from integrations.fireworks import LLMClient
        from integrations.search import get_search_adapter
        from integrations.sources import SourceFetcher
        return LLMClient(settings), get_search_adapter(settings), SourceFetcher(settings)

    return factory


class Engine:
    def __init__(self, store: Store, settings: Settings, handlers: dict[str, Handler],
                 agent_names: dict[str, str], planner: Planner,
                 context_factory: ContextFactory | None = None, *,
                 lease_s: int = DEFAULT_LEASE_S, core_tasks: tuple[str, ...] = CORE_TASKS,
                 idle_sleep_s: float = 0.1):
        self.store = store
        self.settings = settings
        self.handlers = handlers
        self.agent_names = agent_names
        self.planner = planner
        self.context_factory = context_factory or default_context_factory(settings)
        self.lease_s = lease_s
        self.core_tasks = core_tasks
        self.idle_sleep_s = idle_sleep_s
        self._job_lock = threading.Lock()  # serialises read-modify-write of Job records inside this process

    # ================================================================= public API
    def start_job(self, project: Project) -> Job:
        """Create a queued job with the planner's initial tasks and link it to the project."""
        job = Job(project_id=project.id, mode=self.settings.effective_mode)  # type: ignore[arg-type]
        project.job_ids.append(job.id)
        self.store.save_project(project)  # parent row first (v2_jobs.project_id references v2_projects)
        self.store.save_job(job)
        specs = [self._named(s) for s in self.planner(project)]
        self.store.add_tasks(job.id, specs)
        job.progress = self._progress(self.store.list_tasks(job.id))
        self.store.save_job(job)
        self._event(job.id, f"Job queued in {job.mode} mode with {len(specs)} initial task(s).", agent="Orchestrator")
        return job

    def tick(self, job_id: str, budget_s: float = 40, max_parallel: int = 4) -> Job:
        """Run ready tasks until nothing is ready or ``budget_s`` is spent. Returns the refreshed job.

        The budget limits when *new* tasks may start; tasks already running are always awaited, so a tick can
        overrun its budget by at most the duration of the slowest in-flight task.
        """
        job = self.store.get_job(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.status in ("completed", "failed"):
            return job
        project = self.store.get_project(job.project_id)
        if project is None:
            return self._fail_job(job_id, f"Project {job.project_id} not found")
        if job.status == "queued":
            job = self._update_job(job_id, status="running")
            self._event(job_id, "Job started.", agent="Orchestrator")

        deadline = time.monotonic() + max(0.0, budget_s)
        workers = max(1, max_parallel)
        inflight: dict[Future[None], str] = {}
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"jra-{job_id[-6:]}") as pool:
            while True:
                if time.monotonic() < deadline and len(inflight) < workers:
                    for task in self._ready(job_id, exclude=set(inflight.values())):
                        if len(inflight) >= workers:
                            break
                        claimed = self.store.claim_task(job_id, task.key, self.lease_s)
                        if claimed is None:
                            continue  # another worker won the claim
                        self._event(job_id, f"Started {claimed.key}" +
                                    (f" (attempt {claimed.attempts}/{claimed.max_attempts})" if claimed.attempts > 1 else ""),
                                    agent=self._agent(claimed), task_key=claimed.key)
                        inflight[pool.submit(self._run_task, project, job, claimed)] = claimed.key
                    self._refresh_progress(job_id)
                if not inflight:
                    break
                done, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                for fut in done:
                    key = inflight.pop(fut)
                    if fut.exception() is not None:  # _run_task never raises; this is a last-resort guard
                        log.error("Task %s crashed the worker: %s", key, fut.exception())
                self._refresh_progress(job_id)
        return self._finalize(job_id)

    def run_to_completion(self, job_id: str, max_seconds: float = 900) -> Job:
        """Drive ticks until the job is terminal (background mode, CLI, tests)."""
        deadline = time.monotonic() + max_seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return self._fail_job(job_id, f"Job did not finish within {max_seconds:.0f} s.")
            job = self.tick(job_id, budget_s=min(40.0, remaining))
            if job.status in ("completed", "failed"):
                return job
            time.sleep(self.idle_sleep_s)  # tasks are running elsewhere; wait for them

    # ================================================================= scheduling
    def _ready(self, job_id: str, exclude: set[str]) -> list[Task]:
        """Resolve the DAG once: mark skips / dead workers, and return tasks that can be claimed now."""
        tasks = self.store.list_tasks(job_id)
        by_key = {t.key: t for t in tasks}
        now = utcnow()
        ready: list[Task] = []
        blocked_by_missing: list[tuple[Task, list[str]]] = []
        waiting: list[Task] = []
        live_lease = False
        changed = False  # a skip in this pass can unblock (or skip) tasks already examined

        for t in tasks:
            if t.key in exclude:
                continue
            if t.status == "running":
                if t.claimed_until is not None and t.claimed_until > now:
                    live_lease = True
                    continue
                if t.attempts >= t.max_attempts:
                    reason = "Worker stopped responding (lease expired) on the final attempt."
                    self._finish(t, "failed", error=reason)
                    self._event(job_id, f"{t.key} failed: {reason}", level="error", agent=self._agent(t), task_key=t.key)
                    by_key[t.key] = t
                    changed = True
                    continue
                ready.append(t)  # dead worker → reclaim
                continue
            if t.status != "pending":
                continue
            missing = [d for d in t.deps if d not in by_key]
            if missing:
                blocked_by_missing.append((t, missing))
                continue
            dep_states = [by_key[d].status for d in t.deps]
            if any(s not in TERMINAL_TASK_STATUSES for s in dep_states):
                waiting.append(t)
                continue
            bad = [d for d in t.deps if by_key[d].status != "done"]
            if bad and not t.tolerate_failed_deps:
                self._skip(t, f"Skipped: dependency {', '.join(bad)} did not succeed.")
                by_key[t.key] = t.model_copy(update={"status": "skipped"})
                changed = True
                continue
            ready.append(t)

        # Deadlock resolution. A missing dependency can only still appear while some task is running (it may
        # create it); with nothing ready or running anywhere, the waiting tasks can never run.
        if not ready and changed:
            return self._ready(job_id, exclude)
        if not ready and not live_lease and not exclude:
            if blocked_by_missing:
                for t, missing in blocked_by_missing:
                    self._skip(t, f"Skipped: dependency {', '.join(missing)} was never created.")
                return self._ready(job_id, exclude)  # skips may cascade to their dependants
            if waiting:  # only a dependency cycle leaves pending tasks with pending deps and nothing to run
                for t in waiting:
                    self._skip(t, "Skipped: circular dependency between tasks.")
        return ready

    def _skip(self, task: Task, reason: str) -> None:
        claimed = self.store.claim_task(task.job_id, task.key, self.lease_s)  # atomic: only one worker skips
        if claimed is None:
            return
        claimed.attempts = task.attempts  # a skip is not an attempt
        self._finish(claimed, "skipped", detail=reason)
        self._event(task.job_id, reason, level="warn", agent=self._agent(task), task_key=task.key)

    # ================================================================= execution
    def _run_task(self, project: Project, job: Job, task: Task) -> None:
        """Execute one claimed task. Never raises: every outcome is persisted on the task."""
        agent = self._agent(task)
        started = time.perf_counter()
        llm = None
        try:
            llm, search, fetcher = self.context_factory(project, job)
            handler = self.handlers.get(task.kind)
            if handler is None:
                task.attempts = task.max_attempts  # retrying cannot help
                raise LookupError(f"No handler registered for task kind '{task.kind}'.")
            ctx = self._context(project, job, task, agent, llm, search, fetcher)
            result = handler(ctx, task)
            if result.new_tasks:
                created = self.store.add_tasks(job.id, [self._named(s) for s in result.new_tasks])
                if created:
                    self._event(job.id, f"{task.key} planned {len(created)} new task(s).", agent=agent,
                                task_key=task.key)
            ms = int((time.perf_counter() - started) * 1000)
            self._store_telemetry(job.id, task, llm)
            self._finish(task, "done", detail=result.detail, duration_ms=ms)
            self._event(job.id, f"Finished {task.key} in {ms} ms" + (f" — {result.detail}" if result.detail else ""),
                        agent=agent, task_key=task.key)
        except Exception as err:  # noqa: BLE001 — handler failures are data, not crashes
            ms = int((time.perf_counter() - started) * 1000)
            message = f"{type(err).__name__}: {err}"[:1000]
            log.warning("Task %s/%s failed (attempt %s/%s): %s", job.id, task.key, task.attempts, task.max_attempts,
                        message)
            try:
                self._store_telemetry(job.id, task, llm)
                if task.attempts < task.max_attempts:
                    self._finish(task, "pending", error=message, duration_ms=ms, retry=True)
                    self._event(job.id, f"{task.key} failed (attempt {task.attempts}/{task.max_attempts}), "
                                        f"retrying: {message}", level="warn", agent=agent, task_key=task.key)
                else:
                    self._finish(task, "failed", error=message, duration_ms=ms)
                    self._event(job.id, f"{task.key} failed: {message}", level="error", agent=agent, task_key=task.key)
            except Exception:  # pragma: no cover - storage down; the lease will expire and the task be reclaimed
                log.exception("Could not persist failure of %s/%s", job.id, task.key)

    def _context(self, project: Project, job: Job, task: Task, agent: str, llm, search, fetcher) -> TaskContext:
        store, job_id = self.store, job.id

        def _put(kind: str, key: str, data: dict[str, Any]) -> None:
            store.put_artifact(Artifact(job_id=job_id, kind=kind, key=key, data=data))

        def _log(message: str, level: str = "info") -> None:
            self._event(job_id, message, level=level, agent=agent, task_key=task.key)

        return TaskContext(
            settings=self.settings, project=project, job=job, llm=llm, search=search, fetcher=fetcher,
            _get=lambda kind, key: store.get_artifact(job_id, kind, key),
            _list=lambda kind: store.list_artifacts(job_id, kind),
            _put=_put, _log=_log, agent=agent, task_key=task.key,
        )

    def _store_telemetry(self, job_id: str, task: Task, llm) -> None:
        calls = list(getattr(llm, "calls", None) or [])
        if not calls:
            return
        for c in calls:
            c.setdefault("task_key", task.key)
            c.setdefault("task_attempt", task.attempts)
        previous = self.store.get_artifact(job_id, "telemetry", task.key)
        if previous:  # keep the cost of earlier (failed) attempts
            calls = [c for c in previous.data.get("calls", []) if c.get("task_attempt") != task.attempts] + calls
        self.store.put_artifact(Artifact(job_id=job_id, kind="telemetry", key=task.key,
                                         data=TelemetryLog(calls=calls).model_dump(mode="json")))

    def _finish(self, task: Task, status: str, *, detail: str | None = None, error: str | None = None,
                duration_ms: int | None = None, retry: bool = False) -> None:
        now = utcnow()
        task.status = status  # type: ignore[assignment]
        task.claimed_until = None
        if detail is not None:
            task.detail = detail
        task.error = error if status != "done" else None
        task.duration_ms = duration_ms
        task.finished_at = None if retry else now
        self.store.finish_task(task)

    # ================================================================= job bookkeeping
    def _finalize(self, job_id: str) -> Job:
        tasks = self.store.list_tasks(job_id)
        progress = self._progress(tasks)
        if tasks and all(t.status in TERMINAL_TASK_STATUSES for t in tasks):
            broken = [t.key for t in tasks if t.key in self.core_tasks and t.status in ("failed", "skipped")]
            if broken:
                return self._close(job_id, "failed", progress, f"Core task(s) did not succeed: {', '.join(broken)}.")
            return self._close(job_id, "completed", progress, None)
        if not tasks:
            return self._close(job_id, "failed", progress, "The planner created no tasks.")
        return self._update_job(job_id, progress=progress)

    def _close(self, job_id: str, status: str, progress: JobProgress, error: str | None) -> Job:
        with self._job_lock:
            job = self.store.get_job(job_id)
            if job is None:
                raise KeyError(job_id)
            if job.status in ("completed", "failed"):
                return job
            now = utcnow()
            job.status, job.progress, job.error = status, progress, error  # type: ignore[assignment]
            job.updated_at = job.finished_at = now
            self.store.save_job(job)
        degraded = progress.failed
        msg = (f"Job completed: {progress.done}/{progress.total} tasks done" +
               (f", {degraded} failed (degraded result)." if degraded else ".")) if status == "completed" \
            else f"Job failed: {error}"
        self._event(job_id, msg, level="info" if status == "completed" else "error", agent="Orchestrator")
        return job

    def _fail_job(self, job_id: str, error: str) -> Job:
        return self._close(job_id, "failed", self._progress(self.store.list_tasks(job_id)), error)

    def _update_job(self, job_id: str, **changes: Any) -> Job:
        with self._job_lock:
            job = self.store.get_job(job_id)
            if job is None:
                raise KeyError(job_id)
            if job.status in ("completed", "failed"):
                return job  # never move a finished job backwards
            for k, v in changes.items():
                setattr(job, k, v)
            job.updated_at = utcnow()
            self.store.save_job(job)
            return job

    def _refresh_progress(self, job_id: str) -> None:
        self._update_job(job_id, progress=self._progress(self.store.list_tasks(job_id)))

    @staticmethod
    def _progress(tasks: list[Task]) -> JobProgress:
        p = JobProgress(total=len(tasks))
        for t in tasks:
            if t.status == "done":
                p.done += 1
            elif t.status in ("failed", "skipped"):
                p.failed += 1
            elif t.status == "running":
                p.running += 1
            else:
                p.pending += 1
        return p

    # ================================================================= helpers
    def _agent(self, task: Task | TaskSpec) -> str:
        return task.agent or self.agent_names.get(task.kind, task.kind.replace("_", " ").title())

    def _named(self, spec: TaskSpec) -> TaskSpec:
        return spec if spec.agent else spec.model_copy(update={"agent": self._agent(spec)})

    def _event(self, job_id: str, message: str, *, level: str = "info", agent: str = "",
               task_key: str | None = None) -> None:
        try:
            self.store.append_event(Event(job_id=job_id, level=_LEVELS.get(str(level).lower(), "info"),  # type: ignore[arg-type]
                                          agent=agent, task_key=task_key, message=str(message)[:2000]))
        except Exception:  # pragma: no cover - the console is best-effort; never fail a task for a log line
            log.exception("Could not append event for job %s", job_id)


__all__ = ["Engine", "CORE_TASKS", "DEFAULT_LEASE_S", "default_context_factory"]

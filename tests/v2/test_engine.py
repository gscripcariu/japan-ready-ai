"""Engine tests with FAKE handlers and planner (independent of the real agents)."""
from __future__ import annotations

import threading
import time
from collections import Counter
from datetime import timedelta
from typing import Any

import pytest

from core.config import Settings
from core.contracts import CompanyProfile, HandlerResult, Project, Task, TaskSpec
from core.demo import DEMO_COMPANY
from core.engine import Engine
from core.runtime import TaskContext
from core.schemas import utcnow
from core.store import LocalStore, Store
from tests.v2.test_store import make_supabase

AGENT_NAMES = {"intake": "Intake Agent", "work": "Worker", "flaky": "Flaky Agent", "broken": "Broken Agent",
               "qa": "Quality Assurance"}


class FakeLLM:
    """Stands in for integrations.fireworks.LLMClient: only the `.calls` telemetry list matters to the engine."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def record(self, agent: str) -> None:
        self.calls.append({"agent": agent, "mode": "mock", "ms": 1})


def fake_context_factory(project: Project, job) -> tuple[Any, Any, Any]:
    return FakeLLM(), None, None


def planner(project: Project) -> list[TaskSpec]:
    return [TaskSpec(key="intake", kind="intake")]


class Scenario:
    """A small DAG that exercises fan-out, retries, permanent failure, skipping and tolerant tasks."""

    def __init__(self, sleep_s: float = 0.0) -> None:
        self.runs: Counter[str] = Counter()
        self.lock = threading.Lock()
        self.sleep_s = sleep_s

    def _count(self, task: Task) -> int:
        with self.lock:
            self.runs[task.key] += 1
            return self.runs[task.key]

    def intake(self, ctx: TaskContext, task: Task) -> HandlerResult:
        self._count(task)
        ctx.llm.record("intake")
        ctx.put("producer_profile", "main", ctx.project.company or DEMO_COMPANY)
        ctx.log("Read the producer profile", "warning")  # level is normalised to "warn"
        return HandlerResult(detail="profile ready", new_tasks=[
            TaskSpec(key="product:p1", kind="work", deps=["intake"]),
            TaskSpec(key="discovery", kind="work", deps=["product:p1"]),
            *[TaskSpec(key=f"dossier:{i}", kind="work", deps=["discovery"]) for i in range(4)],
            TaskSpec(key="flaky", kind="flaky", deps=["intake"]),
            TaskSpec(key="broken", kind="broken", deps=["intake"]),
            TaskSpec(key="after_broken", kind="work", deps=["broken"]),
            TaskSpec(key="qa", kind="qa", deps=["discovery", "flaky", "broken", "after_broken",
                                                *[f"dossier:{i}" for i in range(4)]], tolerate_failed_deps=True),
        ])

    def work(self, ctx: TaskContext, task: Task) -> HandlerResult:
        self._count(task)
        if self.sleep_s:
            time.sleep(self.sleep_s)
        ctx.put("work", task.key, CompanyProfile(name=task.key, description="x", products=DEMO_COMPANY.products))
        return HandlerResult(detail=f"did {task.key}")

    def flaky(self, ctx: TaskContext, task: Task) -> HandlerResult:
        ctx.llm.record("flaky")
        if self._count(task) == 1:
            raise RuntimeError("transient upstream error")
        return HandlerResult(detail="recovered")

    def broken(self, ctx: TaskContext, task: Task) -> HandlerResult:
        self._count(task)
        raise ValueError("always broken")

    def qa(self, ctx: TaskContext, task: Task) -> HandlerResult:
        self._count(task)
        return HandlerResult(detail=f"saw {len(ctx.artifacts('work', CompanyProfile))} work artifacts")

    def handlers(self) -> dict[str, Any]:
        return {"intake": self.intake, "work": self.work, "flaky": self.flaky, "broken": self.broken, "qa": self.qa}


def make_engine(store: Store, scenario: Scenario | None = None, **kw: Any) -> tuple[Engine, Scenario]:
    sc = scenario or Scenario()
    settings = Settings(jra_mode="mock", search_provider="none")
    return Engine(store, settings, sc.handlers(), AGENT_NAMES, planner, fake_context_factory, **kw), sc


def new_project(store: Store) -> Project:
    p = Project(company=DEMO_COMPANY.model_copy(deep=True))
    store.save_project(p)
    return p


@pytest.fixture
def store(tmp_path) -> LocalStore:
    return LocalStore(tmp_path / "engine.json")


# =============================================================================
def test_start_job_creates_queued_job_with_planner_tasks(store):
    engine, _ = make_engine(store)
    project = new_project(store)
    job = engine.start_job(project)
    assert job.status == "queued" and job.mode == "mock"
    assert store.get_project(project.id).job_ids == [job.id]
    tasks = store.list_tasks(job.id)
    assert [(t.key, t.agent, t.status) for t in tasks] == [("intake", "Intake Agent", "pending")]
    assert store.get_job(job.id).progress.total == 1
    assert "queued" in store.list_events(job.id)[0].message


def test_full_run_retries_skips_and_tolerates(store):
    engine, sc = make_engine(store)
    job = engine.start_job(new_project(store))
    job = engine.run_to_completion(job.id, max_seconds=10)

    assert job.status == "completed" and job.finished_at is not None and job.error is None
    tasks = {t.key: t for t in store.list_tasks(job.id)}
    assert tasks["flaky"].status == "done" and tasks["flaky"].attempts == 2 and sc.runs["flaky"] == 2
    assert tasks["broken"].status == "failed" and tasks["broken"].attempts == 2
    assert "always broken" in (tasks["broken"].error or "")
    assert tasks["after_broken"].status == "skipped" and sc.runs["after_broken"] == 0
    assert tasks["after_broken"].attempts == 0 and "broken" in tasks["after_broken"].detail
    assert tasks["qa"].status == "done" and tasks["qa"].detail == "saw 6 work artifacts"
    assert all(sc.runs[k] == 1 for k in ("intake", "product:p1", "discovery", "dossier:0", "qa"))
    assert tasks["dossier:3"].agent == "Worker" and tasks["dossier:3"].duration_ms is not None

    p = job.progress
    assert (p.total, p.done, p.failed, p.running, p.pending) == (11, 9, 2, 0, 0)

    events = store.list_events(job.id)
    msgs = [e.message for e in events]
    assert any(m.startswith("Started intake") for m in msgs)
    assert any(m.startswith("Finished intake") and "profile ready" in m for m in msgs)
    assert any("flaky failed (attempt 1/2), retrying" in m for m in msgs)
    assert any(e.level == "error" and e.task_key == "broken" for e in events)
    assert any(e.level == "warn" and e.agent == "Intake Agent" and "producer profile" in e.message for e in events)
    assert all(e.agent for e in events)
    assert msgs[-1].startswith("Job completed")
    assert [e.seq for e in events] == sorted(e.seq for e in events)

    tele = store.get_artifact(job.id, "telemetry", "flaky")
    assert tele is not None and [c["task_attempt"] for c in tele.data["calls"]] == [1, 2]
    assert store.get_artifact(job.id, "telemetry", "intake").data["calls"][0]["task_key"] == "intake"
    assert store.get_artifact(job.id, "telemetry", "qa") is None  # no model calls → no telemetry artifact
    assert store.get_artifact(job.id, "producer_profile", "main") is not None


def test_core_task_failure_fails_the_job(store):
    sc = Scenario()
    engine, _ = make_engine(store, sc)
    engine.handlers["intake"] = sc.broken
    job = engine.run_to_completion(engine.start_job(new_project(store)).id, max_seconds=10)
    assert job.status == "failed" and "intake" in (job.error or "")
    assert store.list_events(job.id)[-1].level == "error"


def test_missing_handler_fails_without_retry(store):
    engine, sc = make_engine(store)
    del engine.handlers["qa"]
    job = engine.run_to_completion(engine.start_job(new_project(store)).id, max_seconds=10)
    qa = next(t for t in store.list_tasks(job.id) if t.key == "qa")
    assert qa.status == "failed" and "No handler" in (qa.error or "")
    assert job.status == "completed"  # qa is not a core task: degraded, not failed


def test_missing_dependency_and_cycle_are_skipped(store):
    engine, _ = make_engine(store)
    job = engine.start_job(new_project(store))
    store.add_tasks(job.id, [TaskSpec(key="orphan", kind="work", deps=["never-created"]),
                             TaskSpec(key="child", kind="work", deps=["orphan"]),
                             TaskSpec(key="c1", kind="work", deps=["c2"]),
                             TaskSpec(key="c2", kind="work", deps=["c1"])])
    job = engine.run_to_completion(job.id, max_seconds=10)
    tasks = {t.key: t for t in store.list_tasks(job.id)}
    assert tasks["orphan"].status == "skipped" and "never created" in tasks["orphan"].detail
    assert tasks["child"].status == "skipped"
    assert tasks["c1"].status == tasks["c2"].status == "skipped" and "circular" in tasks["c1"].detail
    assert job.status == "completed"


def test_tick_budget_zero_starts_nothing_then_completes(store):
    engine, _ = make_engine(store)
    job = engine.start_job(new_project(store))
    job = engine.tick(job.id, budget_s=0)
    assert job.status == "running" and job.progress.pending == 1
    job = engine.tick(job.id, budget_s=30)
    assert job.status == "completed"
    assert engine.tick(job.id).status == "completed"  # ticking a finished job is a no-op


def test_concurrent_ticks_never_run_a_task_twice(store):
    sc = Scenario(sleep_s=0.02)
    engine, _ = make_engine(store, sc)
    job = engine.start_job(new_project(store))
    errors: list[BaseException] = []

    def drive() -> None:
        try:
            for _ in range(200):
                if engine.tick(job.id, budget_s=5, max_parallel=3).status in ("completed", "failed"):
                    return
                time.sleep(0.01)
        except BaseException as err:  # pragma: no cover
            errors.append(err)

    threads = [threading.Thread(target=drive) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert not errors
    assert store.get_job(job.id).status == "completed"
    assert sc.runs["flaky"] == 2 and sc.runs["broken"] == 2  # retries, not duplicates
    assert all(n == 1 for k, n in sc.runs.items() if k not in ("flaky", "broken")), sc.runs


def test_two_engines_on_separate_store_instances_share_work(tmp_path):
    path = tmp_path / "shared.json"
    sc = Scenario(sleep_s=0.01)
    e1, _ = make_engine(LocalStore(path), sc)
    e2, _ = make_engine(LocalStore(path), sc)
    job = e1.start_job(new_project(e1.store))
    t = threading.Thread(target=e2.run_to_completion, args=(job.id, 10))
    t.start()
    e1.run_to_completion(job.id, max_seconds=10)
    t.join(timeout=15)
    assert all(n == 1 for k, n in sc.runs.items() if k not in ("flaky", "broken")), sc.runs


def test_expired_lease_is_reclaimed(store):
    engine, sc = make_engine(store)
    job = engine.start_job(new_project(store))
    dead = store.claim_task(job.id, "intake", lease_s=60)  # a worker claims intake, then dies
    assert engine.tick(job.id, budget_s=1).status == "running"  # live lease: nobody else may run it
    assert sc.runs["intake"] == 0
    dead.claimed_until = utcnow() - timedelta(seconds=1)
    store.finish_task(dead)
    job = engine.run_to_completion(job.id, max_seconds=10)
    intake = next(t for t in store.list_tasks(job.id) if t.key == "intake")
    assert intake.status == "done" and intake.attempts == 2 and sc.runs["intake"] == 1
    assert job.status == "completed"


def test_expired_lease_on_final_attempt_fails_task(store):
    engine, sc = make_engine(store)
    job = engine.start_job(new_project(store))
    t = store.claim_task(job.id, "intake", lease_s=60)
    t.attempts, t.claimed_until = t.max_attempts, utcnow() - timedelta(seconds=1)
    store.finish_task(t)
    job = engine.run_to_completion(job.id, max_seconds=10)
    intake = store.list_tasks(job.id)[0]
    assert intake.status == "failed" and "lease expired" in (intake.error or "")
    assert job.status == "failed" and sc.runs["intake"] == 0


def test_run_to_completion_times_out(store):
    sc = Scenario(sleep_s=0.3)
    engine, _ = make_engine(store, sc)
    job = engine.start_job(new_project(store))
    job = engine.run_to_completion(job.id, max_seconds=0.2)
    assert job.status == "failed" and "did not finish" in (job.error or "")


def test_unknown_job_raises(store):
    engine, _ = make_engine(store)
    with pytest.raises(KeyError):
        engine.tick("job_missing")


def test_engine_runs_on_supabase_store():
    s, _ = make_supabase()
    engine, sc = make_engine(s)
    job = engine.run_to_completion(engine.start_job(new_project(s)).id, max_seconds=10)
    assert job.status == "completed"
    assert {t.key: t.status for t in s.list_tasks(job.id)}["after_broken"] == "skipped"
    assert sc.runs["flaky"] == 2

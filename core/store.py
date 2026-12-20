"""v2 persistence for the durable task engine (see docs/v2/CONTRACTS.md §2).

Two interchangeable implementations of the :class:`Store` protocol:

``LocalStore``
    One JSON file guarded by a process-wide lock and written with an atomic replace. Zero setup; ideal for
    development, tests and single-process hosting. A small mtime-checked cache avoids re-parsing the file on
    every read.

``SupabaseStore``
    PostgREST (Supabase) with the service key, server-side only. Tables come from
    ``database/migrations/002_v2_engine.sql``. Task claims are an optimistic compare-and-set: a conditional
    ``PATCH`` that only matches the row in the state we observed (status + attempts [+ expired lease]).
    PostgREST returns the updated row when the claim succeeded and nothing when another worker won.

``get_store(settings)`` picks Supabase when ``STORAGE_BACKEND=supabase`` **and** a service key exists.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx

from core.config import Settings, get_settings
from core.contracts import Artifact, Event, Job, Project, Task, TaskSpec
from core.schemas import utcnow

log = logging.getLogger(__name__)

TERMINAL_TASK_STATUSES = frozenset({"done", "failed", "skipped"})


class StoreError(RuntimeError):
    """Raised when the storage backend cannot complete an operation."""


@runtime_checkable
class Store(Protocol):
    # projects
    def save_project(self, p: Project) -> None: ...
    def get_project(self, project_id: str) -> Project | None: ...
    def list_projects(self) -> list[Project]: ...
    # jobs
    def save_job(self, j: Job) -> None: ...
    def get_job(self, job_id: str) -> Job | None: ...
    # tasks
    def add_tasks(self, job_id: str, specs: list[TaskSpec]) -> list[Task]: ...
    def list_tasks(self, job_id: str) -> list[Task]: ...
    def claim_task(self, job_id: str, key: str, lease_s: int) -> Task | None: ...
    def finish_task(self, task: Task) -> None: ...
    # artifacts
    def put_artifact(self, a: Artifact) -> None: ...
    def get_artifact(self, job_id: str, kind: str, key: str) -> Artifact | None: ...
    def list_artifacts(self, job_id: str, kind: str | None = None) -> list[Artifact]: ...
    # events
    def append_event(self, e: Event) -> Event: ...
    def list_events(self, job_id: str, after_seq: int = 0, limit: int = 500) -> list[Event]: ...


def _claimable(task: Task, now: datetime) -> bool:
    """A task can be claimed when pending, or when running under a lease that has expired (dead worker)."""
    if task.status == "pending":
        return True
    return task.status == "running" and task.claimed_until is not None and task.claimed_until <= now


def _claimed(task: Task, now: datetime, lease_s: int) -> Task:
    return task.model_copy(update={
        "status": "running", "attempts": task.attempts + 1, "started_at": now,
        "claimed_until": now + timedelta(seconds=max(1, lease_s)), "finished_at": None, "duration_ms": None,
    })


def _dedupe_specs(specs: list[TaskSpec]) -> list[TaskSpec]:
    seen: set[str] = set()
    out: list[TaskSpec] = []
    for s in specs:
        if s.key not in seen:
            seen.add(s.key)
            out.append(s)
    return out


def _task_from_spec(job_id: str, spec: TaskSpec) -> Task:
    return Task(job_id=job_id, **spec.model_dump())


# =============================================================================
# Local JSON file
# =============================================================================
_FILE_LOCKS: dict[str, threading.RLock] = {}
_FILE_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with _FILE_LOCKS_GUARD:
        return _FILE_LOCKS.setdefault(key, threading.RLock())


def _empty() -> dict[str, Any]:
    return {"version": 2, "projects": {}, "jobs": {}, "tasks": {}, "artifacts": {}, "events": {}}


class LocalStore:
    """Single JSON file store. Safe across threads of one process (instances on the same path share a lock)."""

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = _lock_for(self.path)
        self._cache: dict[str, Any] | None = None
        self._stamp: tuple[int, int] | None = None
        with self._lock:
            if not self.path.exists():
                self._commit(_empty())

    # ------------------------------------------------------------ file I/O
    def _load(self) -> dict[str, Any]:
        """Return the current document (caller must hold the lock). Re-reads only when the file changed."""
        try:
            st = self.path.stat()
        except FileNotFoundError:
            self._commit(_empty())
            return self._cache  # type: ignore[return-value]
        stamp = (st.st_mtime_ns, st.st_size)
        if self._cache is None or stamp != self._stamp:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8") or "{}")
            except json.JSONDecodeError as err:
                raise StoreError(f"Local store {self.path} is corrupt: {err}") from err
            base = _empty()
            base.update({k: v for k, v in data.items() if k in base})
            self._cache, self._stamp = base, stamp
        return self._cache

    def _commit(self, data: dict[str, Any]) -> None:
        tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as err:
            self._cache, self._stamp = None, None  # never trust a cache that differs from disk
            tmp.unlink(missing_ok=True)
            raise StoreError(f"Cannot write local store {self.path}: {err}") from err
        st = self.path.stat()
        self._cache, self._stamp = data, (st.st_mtime_ns, st.st_size)

    # ------------------------------------------------------------ projects
    def save_project(self, p: Project) -> None:
        with self._lock:
            d = self._load()
            d["projects"][p.id] = p.model_dump(mode="json")
            self._commit(d)

    def get_project(self, project_id: str) -> Project | None:
        with self._lock:
            raw = self._load()["projects"].get(project_id)
        return Project.model_validate(raw) if raw else None

    def list_projects(self) -> list[Project]:
        with self._lock:
            rows = list(self._load()["projects"].values())
        projects = [Project.model_validate(r) for r in rows]
        return sorted(projects, key=lambda p: p.created_at, reverse=True)

    # ------------------------------------------------------------ jobs
    def save_job(self, j: Job) -> None:
        with self._lock:
            d = self._load()
            d["jobs"][j.id] = j.model_dump(mode="json")
            self._commit(d)

    def get_job(self, job_id: str) -> Job | None:
        with self._lock:
            raw = self._load()["jobs"].get(job_id)
        return Job.model_validate(raw) if raw else None

    # ------------------------------------------------------------ tasks
    def add_tasks(self, job_id: str, specs: list[TaskSpec]) -> list[Task]:
        created: list[Task] = []
        with self._lock:
            d = self._load()
            bucket = d["tasks"].setdefault(job_id, {})
            for spec in _dedupe_specs(specs):
                if spec.key in bucket:
                    continue
                t = _task_from_spec(job_id, spec)
                bucket[spec.key] = t.model_dump(mode="json")
                created.append(t)
            if created:
                self._commit(d)
        return created

    def list_tasks(self, job_id: str) -> list[Task]:
        with self._lock:
            rows = list(self._load()["tasks"].get(job_id, {}).values())
        return [Task.model_validate(r) for r in rows]

    def claim_task(self, job_id: str, key: str, lease_s: int) -> Task | None:
        with self._lock:
            d = self._load()
            raw = d["tasks"].get(job_id, {}).get(key)
            if raw is None:
                return None
            now = utcnow()
            task = Task.model_validate(raw)
            if not _claimable(task, now):
                return None
            claimed = _claimed(task, now, lease_s)
            d["tasks"][job_id][key] = claimed.model_dump(mode="json")
            self._commit(d)
            return claimed

    def finish_task(self, task: Task) -> None:
        with self._lock:
            d = self._load()
            d["tasks"].setdefault(task.job_id, {})[task.key] = task.model_dump(mode="json")
            self._commit(d)

    # ------------------------------------------------------------ artifacts
    def put_artifact(self, a: Artifact) -> None:
        with self._lock:
            d = self._load()
            d["artifacts"].setdefault(a.job_id, {}).setdefault(a.kind, {})[a.key] = a.model_dump(mode="json")
            self._commit(d)

    def get_artifact(self, job_id: str, kind: str, key: str) -> Artifact | None:
        with self._lock:
            raw = self._load()["artifacts"].get(job_id, {}).get(kind, {}).get(key)
        return Artifact.model_validate(raw) if raw else None

    def list_artifacts(self, job_id: str, kind: str | None = None) -> list[Artifact]:
        with self._lock:
            by_kind = self._load()["artifacts"].get(job_id, {})
            rows = list(by_kind.get(kind, {}).values()) if kind else [r for b in by_kind.values() for r in b.values()]
        return [Artifact.model_validate(r) for r in rows]

    # ------------------------------------------------------------ events
    def append_event(self, e: Event) -> Event:
        with self._lock:
            d = self._load()
            log_ = d["events"].setdefault(e.job_id, [])
            stored = e.model_copy(update={"seq": (log_[-1]["seq"] if log_ else 0) + 1})
            log_.append(stored.model_dump(mode="json"))
            self._commit(d)
        return stored

    def list_events(self, job_id: str, after_seq: int = 0, limit: int = 500) -> list[Event]:
        with self._lock:
            rows = [r for r in self._load()["events"].get(job_id, []) if r["seq"] > after_seq][: max(0, limit)]
        return [Event.model_validate(r) for r in rows]


# =============================================================================
# Supabase / PostgREST
# =============================================================================
def _ts(dt: datetime | None) -> str | None:
    return dt.isoformat().replace("+00:00", "Z") if dt else None


def _auth_headers(key: str) -> dict[str, str]:
    """Legacy service_role keys are JWTs and go in both headers. New-style secret keys
    (sb_secret_...) are not JWTs, so they are sent only as the apikey header."""
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


class SupabaseStore:
    """PostgREST-backed store. Uses the service key: never expose this class to a browser."""

    def __init__(self, url: str, service_key: str, transport: httpx.BaseTransport | None = None,
                 timeout_s: float = 20.0):
        if not url or not service_key:
            raise ValueError("SupabaseStore needs SUPABASE_URL and SUPABASE_SERVICE_KEY")
        self._client = httpx.Client(
            base_url=url.rstrip("/") + "/rest/v1",
            timeout=timeout_s,
            transport=transport,
            headers=_auth_headers(service_key),
        )

    def close(self) -> None:
        self._client.close()

    # ------------------------------------------------------------ http helpers
    def _req(self, method: str, table: str, *, params: dict[str, str] | None = None, json_body: Any = None,
             prefer: str | None = None) -> list[dict[str, Any]]:
        headers = {"Prefer": prefer} if prefer else None
        try:
            r = self._client.request(method, f"/{table}", params=params, json=json_body, headers=headers)
        except httpx.HTTPError as err:
            raise StoreError(f"Supabase {method} {table} failed: {err}") from err
        if r.status_code >= 400:
            raise StoreError(f"Supabase {method} {table} → HTTP {r.status_code}: {r.text[:300]}")
        if not r.content:
            return []
        data = r.json()
        return data if isinstance(data, list) else [data]

    def _upsert(self, table: str, row: dict[str, Any], on_conflict: str) -> None:
        self._req("POST", table, params={"on_conflict": on_conflict}, json_body=row,
                  prefer="resolution=merge-duplicates,return=minimal")

    # ------------------------------------------------------------ projects
    def save_project(self, p: Project) -> None:
        self._upsert("v2_projects", {"id": p.id, "created_at": _ts(p.created_at), "body": p.model_dump(mode="json")},
                     "id")

    def get_project(self, project_id: str) -> Project | None:
        rows = self._req("GET", "v2_projects", params={"id": f"eq.{project_id}", "select": "body"})
        return Project.model_validate(rows[0]["body"]) if rows else None

    def list_projects(self) -> list[Project]:
        rows = self._req("GET", "v2_projects", params={"select": "body", "order": "created_at.desc"})
        return [Project.model_validate(r["body"]) for r in rows]

    # ------------------------------------------------------------ jobs
    def save_job(self, j: Job) -> None:
        self._upsert("v2_jobs", {"id": j.id, "project_id": j.project_id, "status": j.status,
                                 "created_at": _ts(j.created_at), "updated_at": _ts(j.updated_at),
                                 "body": j.model_dump(mode="json")}, "id")

    def get_job(self, job_id: str) -> Job | None:
        rows = self._req("GET", "v2_jobs", params={"id": f"eq.{job_id}", "select": "body"})
        return Job.model_validate(rows[0]["body"]) if rows else None

    # ------------------------------------------------------------ tasks
    @staticmethod
    def _task_row(t: Task) -> dict[str, Any]:
        return {"job_id": t.job_id, "key": t.key, "kind": t.kind, "status": t.status, "attempts": t.attempts,
                "claimed_until": _ts(t.claimed_until), "updated_at": _ts(utcnow()), "body": t.model_dump(mode="json")}

    def add_tasks(self, job_id: str, specs: list[TaskSpec]) -> list[Task]:
        tasks = [_task_from_spec(job_id, s) for s in _dedupe_specs(specs)]
        if not tasks:
            return []
        rows = self._req("POST", "v2_tasks", params={"on_conflict": "job_id,key"},
                         json_body=[self._task_row(t) for t in tasks],
                         prefer="resolution=ignore-duplicates,return=representation")
        return [Task.model_validate(r["body"]) for r in rows]

    def list_tasks(self, job_id: str) -> list[Task]:
        rows = self._req("GET", "v2_tasks", params={"job_id": f"eq.{job_id}", "select": "body", "order": "ord.asc"})
        return [Task.model_validate(r["body"]) for r in rows]

    def claim_task(self, job_id: str, key: str, lease_s: int) -> Task | None:
        rows = self._req("GET", "v2_tasks", params={"job_id": f"eq.{job_id}", "key": f"eq.{key}", "select": "body"})
        if not rows:
            return None
        now = utcnow()
        task = Task.model_validate(rows[0]["body"])
        if not _claimable(task, now):
            return None
        # Compare-and-set on the state we observed. `attempts` grows on every claim, so it acts as a version.
        cond = {"job_id": f"eq.{job_id}", "key": f"eq.{key}", "status": f"eq.{task.status}",
                "attempts": f"eq.{task.attempts}"}
        if task.status == "running":
            cond["claimed_until"] = f"lt.{_ts(now)}"
        claimed = _claimed(task, now, lease_s)
        row = self._task_row(claimed)
        updated = self._req("PATCH", "v2_tasks", params=cond,
                            json_body={k: row[k] for k in ("status", "attempts", "claimed_until", "updated_at", "body")},
                            prefer="return=representation")
        return Task.model_validate(updated[0]["body"]) if updated else None

    def finish_task(self, task: Task) -> None:
        row = self._task_row(task)
        self._req("PATCH", "v2_tasks", params={"job_id": f"eq.{task.job_id}", "key": f"eq.{task.key}"},
                  json_body={k: row[k] for k in ("status", "attempts", "claimed_until", "updated_at", "body")},
                  prefer="return=minimal")

    # ------------------------------------------------------------ artifacts
    def put_artifact(self, a: Artifact) -> None:
        self._upsert("v2_artifacts", {"job_id": a.job_id, "kind": a.kind, "key": a.key, "data": a.data,
                                      "updated_at": _ts(a.updated_at)}, "job_id,kind,key")

    _ART_COLS = "job_id,kind,key,data,updated_at"

    def get_artifact(self, job_id: str, kind: str, key: str) -> Artifact | None:
        rows = self._req("GET", "v2_artifacts", params={"job_id": f"eq.{job_id}", "kind": f"eq.{kind}",
                                                         "key": f"eq.{key}", "select": self._ART_COLS})
        return Artifact.model_validate(rows[0]) if rows else None

    def list_artifacts(self, job_id: str, kind: str | None = None) -> list[Artifact]:
        params = {"job_id": f"eq.{job_id}", "select": self._ART_COLS, "order": "ord.asc"}
        if kind:
            params["kind"] = f"eq.{kind}"
        return [Artifact.model_validate(r) for r in self._req("GET", "v2_artifacts", params=params)]

    # ------------------------------------------------------------ events
    def append_event(self, e: Event) -> Event:
        row = {"job_id": e.job_id, "at": _ts(e.at), "level": e.level, "agent": e.agent, "task_key": e.task_key,
               "message": e.message}
        rows = self._req("POST", "v2_events", json_body=row, prefer="return=representation")
        if not rows:
            raise StoreError("Supabase did not return the inserted event")
        return Event.model_validate(rows[0])

    def list_events(self, job_id: str, after_seq: int = 0, limit: int = 500) -> list[Event]:
        rows = self._req("GET", "v2_events", params={
            "job_id": f"eq.{job_id}", "seq": f"gt.{after_seq}", "order": "seq.asc", "limit": str(max(0, limit)),
            "select": "job_id,seq,at,level,agent,task_key,message"})
        return [Event.model_validate(r) for r in rows]


def get_store(settings: Settings | None = None) -> Store:
    """Supabase when STORAGE_BACKEND=supabase and a service key is configured, otherwise the local JSON file."""
    s = settings or get_settings()
    if s.storage_backend == "supabase" and s.supabase_url and s.supabase_service_key:
        return SupabaseStore(s.supabase_url, s.supabase_service_key)
    if s.storage_backend == "supabase":
        log.warning("STORAGE_BACKEND=supabase but SUPABASE_URL/SUPABASE_SERVICE_KEY missing; using the local store")
    return LocalStore(_v2_path(s.local_store_path))


def _v2_path(path: str) -> str:
    """Keep v2 data apart from the v1 file (different document shape): data/local_store.json → …_v2.json."""
    p = Path(path)
    return str(p) if p.stem.endswith("_v2") else str(p.with_name(f"{p.stem}_v2{p.suffix or '.json'}"))


__all__ = ["Store", "StoreError", "LocalStore", "SupabaseStore", "get_store", "TERMINAL_TASK_STATUSES"]

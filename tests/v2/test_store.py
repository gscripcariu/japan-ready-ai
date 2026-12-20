"""Store contract tests, run against LocalStore and SupabaseStore (PostgREST emulated with httpx.MockTransport)."""
from __future__ import annotations

import json
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest

from core.config import Settings
from core.contracts import Artifact, Event, Job, Project, TaskSpec
from core.demo import DEMO_COMPANY
from core.schemas import utcnow
from core.store import LocalStore, Store, StoreError, SupabaseStore, get_store


# =============================================================================
# A small PostgREST emulator — enough of the protocol for SupabaseStore
# =============================================================================
class FakePostgrest:
    PKS = {"v2_projects": ("id",), "v2_jobs": ("id",), "v2_tasks": ("job_id", "key"),
           "v2_artifacts": ("job_id", "kind", "key"), "v2_events": ("seq",)}
    IDENTITY = {"v2_tasks": "ord", "v2_artifacts": "ord", "v2_events": "seq"}
    INTS = {"attempts", "seq", "ord"}
    TIMES = {"claimed_until", "created_at", "updated_at", "at"}

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {t: [] for t in self.PKS}
        self.counters: dict[str, int] = {t: 0 for t in self.IDENTITY}
        self.lock = threading.Lock()
        self.requests: list[httpx.Request] = []
        self.before_patch: Callable[[str, dict[str, str]], None] | None = None
        self.fail_next: int | None = None

    # ------------------------------------------------------------------ filters
    def _cmp(self, col: str, row_val: Any, op: str, raw: str) -> bool:
        if row_val is None:
            return False
        if col in self.INTS:
            a, b = int(row_val), int(raw)
        elif col in self.TIMES:
            a, b = datetime.fromisoformat(str(row_val)), datetime.fromisoformat(raw)
        else:
            a, b = str(row_val), raw
        return {"eq": a == b, "gt": a > b, "lt": a < b}[op]

    def _filter(self, rows: list[dict], params: dict[str, str]) -> list[dict]:
        out = rows
        for col, spec in params.items():
            if col in {"select", "order", "limit", "on_conflict"}:
                continue
            op, raw = spec.split(".", 1)
            out = [r for r in out if self._cmp(col, r.get(col), op, raw)]
        return out

    @staticmethod
    def _project(rows: list[dict], params: dict[str, str]) -> list[dict]:
        cols = params.get("select")
        if not cols or cols == "*":
            return [dict(r) for r in rows]
        keep = cols.split(",")
        return [{k: r.get(k) for k in keep} for r in rows]

    # ------------------------------------------------------------------ handler
    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail_next:
            status, self.fail_next = self.fail_next, None
            return httpx.Response(status, json={"message": "boom"})
        table = request.url.path.rsplit("/", 1)[-1]
        params = dict(parse_qsl(request.url.query.decode()))
        prefer = request.headers.get("prefer", "")
        with self.lock:
            rows = self.tables[table]
            if request.method == "GET":
                found = self._filter(rows, params)
                if "order" in params:
                    col, direction = params["order"].split(".")
                    found = sorted(found, key=lambda r: (r.get(col) is None, r.get(col)), reverse=direction == "desc")
                if "limit" in params:
                    found = found[: int(params["limit"])]
                return httpx.Response(200, json=self._project(found, params))
            body = json.loads(request.content or b"null")
            if request.method == "POST":
                return self._post(table, rows, body if isinstance(body, list) else [body], params, prefer)
            if request.method == "PATCH":
                if self.before_patch:
                    hook, self.before_patch = self.before_patch, None
                    self.lock.release()
                    try:
                        hook(table, params)
                    finally:
                        self.lock.acquire()
                matched = self._filter(rows, params)
                for r in matched:
                    r.update(body)
                if "return=representation" in prefer:
                    return httpx.Response(200, json=[dict(r) for r in matched])
                return httpx.Response(204)
        return httpx.Response(405)

    def _post(self, table: str, rows: list[dict], items: list[dict], params: dict[str, str], prefer: str):
        pk = self.PKS[table]
        conflict = tuple(params["on_conflict"].split(",")) if "on_conflict" in params else pk
        inserted = []
        for item in items:
            item = dict(item)
            existing = next((r for r in rows if all(r.get(c) == item.get(c) for c in conflict)), None) \
                if all(c in item for c in conflict) else None
            if existing is not None:
                if "resolution=merge-duplicates" in prefer:
                    existing.update(item)
                    inserted.append(existing)
                elif "resolution=ignore-duplicates" in prefer:
                    continue
                else:
                    return httpx.Response(409, json={"message": "duplicate key"})
                continue
            if table in self.IDENTITY:
                self.counters[table] += 1
                item[self.IDENTITY[table]] = self.counters[table]
            item.setdefault("created_at", utcnow().isoformat())
            rows.append(item)
            inserted.append(item)
        if "return=representation" in prefer:
            return httpx.Response(201, json=[dict(r) for r in inserted])
        return httpx.Response(201)


def make_supabase() -> tuple[SupabaseStore, FakePostgrest]:
    fake = FakePostgrest()
    return SupabaseStore("https://example.supabase.co", "service-key", transport=httpx.MockTransport(fake)), fake


@pytest.fixture(params=["local", "supabase"])
def store(request, tmp_path) -> Store:
    if request.param == "local":
        return LocalStore(tmp_path / "store.json")
    return make_supabase()[0]


def _job(store: Store) -> Job:
    p = Project(company=DEMO_COMPANY)
    store.save_project(p)
    j = Job(project_id=p.id, mode="mock")
    store.save_job(j)
    return j


# =============================================================================
# Contract tests (both backends)
# =============================================================================
def test_projects_and_jobs_roundtrip(store: Store):
    p1 = Project(company=DEMO_COMPANY)
    p2 = Project(website_url="https://example.ro", created_at=p1.created_at + timedelta(seconds=5))
    store.save_project(p1)
    store.save_project(p2)
    assert store.get_project(p1.id) == p1
    assert store.get_project("missing") is None
    assert [p.id for p in store.list_projects()] == [p2.id, p1.id]  # newest first
    p1.job_ids.append("job_x")
    store.save_project(p1)  # upsert
    assert store.get_project(p1.id).job_ids == ["job_x"]

    j = Job(project_id=p1.id, mode="mock")
    store.save_job(j)
    j.status = "running"
    store.save_job(j)
    assert store.get_job(j.id).status == "running"
    assert store.get_job("nope") is None


def test_add_tasks_ignores_existing_keys(store: Store):
    j = _job(store)
    created = store.add_tasks(j.id, [TaskSpec(key="intake", kind="intake"), TaskSpec(key="a", kind="x", deps=["intake"])])
    assert [t.key for t in created] == ["intake", "a"]
    again = store.add_tasks(j.id, [TaskSpec(key="a", kind="CHANGED"), TaskSpec(key="b", kind="x"),
                                   TaskSpec(key="b", kind="dup")])
    assert [t.key for t in again] == ["b"]
    tasks = store.list_tasks(j.id)
    assert [t.key for t in tasks] == ["intake", "a", "b"]
    assert tasks[1].kind == "x" and tasks[1].deps == ["intake"] and tasks[1].status == "pending"
    assert store.add_tasks(j.id, []) == []


def test_claim_is_exclusive_and_lease_expiry_reclaims(store: Store):
    j = _job(store)
    store.add_tasks(j.id, [TaskSpec(key="t", kind="x")])
    first = store.claim_task(j.id, "t", lease_s=60)
    assert first is not None and first.status == "running" and first.attempts == 1
    assert first.claimed_until > utcnow()
    assert store.claim_task(j.id, "t", lease_s=60) is None  # live lease
    assert store.claim_task(j.id, "missing", lease_s=60) is None

    # Simulate a dead worker: the lease is in the past.
    first.claimed_until = utcnow() - timedelta(seconds=1)
    store.finish_task(first)
    second = store.claim_task(j.id, "t", lease_s=60)
    assert second is not None and second.attempts == 2

    second.status, second.claimed_until, second.detail = "done", None, "ok"
    store.finish_task(second)
    assert store.claim_task(j.id, "t", lease_s=60) is None
    assert store.list_tasks(j.id)[0].detail == "ok"


def test_concurrent_claims_have_exactly_one_winner(store: Store):
    j = _job(store)
    store.add_tasks(j.id, [TaskSpec(key="t", kind="x")])
    barrier = threading.Barrier(8)
    wins: list[Any] = []

    def worker():
        barrier.wait()
        wins.append(store.claim_task(j.id, "t", lease_s=60))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(1 for w in wins if w is not None) == 1


def test_artifacts_upsert_and_filter(store: Store):
    j = _job(store)
    store.put_artifact(Artifact(job_id=j.id, kind="market", key="p1", data={"v": 1}))
    store.put_artifact(Artifact(job_id=j.id, kind="market", key="p2", data={"v": 2}))
    store.put_artifact(Artifact(job_id=j.id, kind="pricing", key="p1", data={"v": 3}))
    store.put_artifact(Artifact(job_id=j.id, kind="market", key="p1", data={"v": 10}))  # upsert
    assert store.get_artifact(j.id, "market", "p1").data == {"v": 10}
    assert store.get_artifact(j.id, "market", "p9") is None
    assert sorted(a.key for a in store.list_artifacts(j.id, "market")) == ["p1", "p2"]
    assert len(store.list_artifacts(j.id)) == 3
    assert store.list_artifacts("other-job") == []


def test_events_get_increasing_seq_and_page(store: Store):
    j = _job(store)
    seqs = [store.append_event(Event(job_id=j.id, message=f"m{i}", agent="A")).seq for i in range(5)]
    assert seqs == sorted(seqs) and len(set(seqs)) == 5
    events = store.list_events(j.id)
    assert [e.message for e in events] == ["m0", "m1", "m2", "m3", "m4"]
    assert [e.message for e in store.list_events(j.id, after_seq=seqs[2])] == ["m3", "m4"]
    assert [e.message for e in store.list_events(j.id, limit=2)] == ["m0", "m1"]


# =============================================================================
# LocalStore specifics
# =============================================================================
def test_local_store_persists_across_instances_and_shares_lock(tmp_path):
    path = tmp_path / "s.json"
    a = LocalStore(path)
    j = _job(a)
    a.add_tasks(j.id, [TaskSpec(key="t", kind="x")])
    b = LocalStore(path)
    assert b.get_job(j.id) == j
    assert b.claim_task(j.id, "t", 30) is not None
    assert a.claim_task(j.id, "t", 30) is None  # a sees b's write (cache invalidated by mtime)
    assert a._lock is b._lock
    assert not list(tmp_path.glob("*.tmp"))  # atomic replace leaves no temp files


def test_local_store_corrupt_file_raises(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(StoreError):
        LocalStore(path).list_projects()


# =============================================================================
# SupabaseStore specifics
# =============================================================================
def test_supabase_sends_service_headers_and_conditional_claim():
    s, fake = make_supabase()
    j = _job(s)
    s.add_tasks(j.id, [TaskSpec(key="t", kind="x")])
    assert s.claim_task(j.id, "t", 30) is not None
    req = fake.requests[-1]
    assert req.method == "PATCH"
    assert req.headers["apikey"] == "service-key" and req.headers["authorization"] == "Bearer service-key"
    assert "return=representation" in req.headers["prefer"]
    q = dict(parse_qsl(req.url.query.decode()))
    assert q["status"] == "eq.pending" and q["attempts"] == "eq.0" and q["key"] == "eq.t"
    insert = next(r for r in fake.requests if r.method == "POST" and r.url.path.endswith("v2_tasks"))
    assert "ignore-duplicates" in insert.headers["prefer"]
    assert dict(parse_qsl(insert.url.query.decode()))["on_conflict"] == "job_id,key"


def test_supabase_claim_lost_race_returns_none():
    s, fake = make_supabase()
    j = _job(s)
    s.add_tasks(j.id, [TaskSpec(key="t", kind="x")])

    def rival_claims_first(table: str, params: dict[str, str]) -> None:
        row = next(r for r in fake.tables["v2_tasks"] if r["key"] == "t")
        row.update(status="running", attempts=1)

    fake.before_patch = rival_claims_first
    assert s.claim_task(j.id, "t", 30) is None


def test_supabase_expired_lease_claim_uses_lease_condition():
    s, fake = make_supabase()
    j = _job(s)
    s.add_tasks(j.id, [TaskSpec(key="t", kind="x")])
    t = s.claim_task(j.id, "t", 30)
    t.claimed_until = utcnow() - timedelta(seconds=5)
    s.finish_task(t)
    again = s.claim_task(j.id, "t", 30)
    assert again is not None and again.attempts == 2
    q = dict(parse_qsl(fake.requests[-1].url.query.decode()))
    assert q["status"] == "eq.running" and q["claimed_until"].startswith("lt.")


def test_supabase_http_error_becomes_store_error():
    s, fake = make_supabase()
    fake.fail_next = 500
    with pytest.raises(StoreError):
        s.list_projects()


def test_get_store_selection(tmp_path):
    local = get_store(Settings(storage_backend="local", local_store_path=str(tmp_path / "data.json")))
    assert isinstance(local, LocalStore) and local.path.name == "data_v2.json"
    fallback = get_store(Settings(storage_backend="supabase", supabase_url="https://x.supabase.co",
                                  supabase_service_key="", local_store_path=str(tmp_path / "d.json")))
    assert isinstance(fallback, LocalStore)
    supa = get_store(Settings(storage_backend="supabase", supabase_url="https://x.supabase.co",
                              supabase_service_key="k"))
    assert isinstance(supa, SupabaseStore)
    with pytest.raises(ValueError):
        SupabaseStore("", "")


def test_supabase_headers_support_both_key_styles():
    from core.store import _auth_headers

    assert "Authorization" not in _auth_headers("sb_secret_abc")
    assert _auth_headers("eyJhbGciOi.x.y")["Authorization"] == "Bearer eyJhbGciOi.x.y"

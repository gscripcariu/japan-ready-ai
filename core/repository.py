"""Persistence.

`LocalJSONRepository` keeps everything in one JSON file — zero setup, ideal for
the demo and tests. `SupabaseRepository` stores the same documents in Postgres
(see database/migrations/001_init.sql) through Supabase's REST API.
Both implement the same small interface, so the API does not care which is used.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Protocol

import httpx

from core.config import Settings, get_settings
from core.schemas import BuyerResponse, PipelineRun, Project


class Repository(Protocol):
    def save_project(self, p: Project) -> None: ...
    def get_project(self, project_id: str) -> Project | None: ...
    def list_projects(self) -> list[Project]: ...
    def save_run(self, r: PipelineRun) -> None: ...
    def get_run(self, run_id: str) -> PipelineRun | None: ...
    def save_response(self, r: BuyerResponse) -> None: ...
    def list_responses(self) -> list[BuyerResponse]: ...


class LocalJSONRepository:
    def __init__(self, path: str):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write({"projects": {}, "runs": {}, "responses": []})

    def _read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, data: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(self.path)

    def save_project(self, p: Project) -> None:
        with self._lock:
            d = self._read()
            d["projects"][p.id] = p.model_dump(mode="json")
            self._write(d)

    def get_project(self, project_id: str) -> Project | None:
        raw = self._read()["projects"].get(project_id)
        return Project.model_validate(raw) if raw else None

    def list_projects(self) -> list[Project]:
        return [Project.model_validate(v) for v in self._read()["projects"].values()]

    def save_run(self, r: PipelineRun) -> None:
        with self._lock:
            d = self._read()
            d["runs"][r.id] = r.model_dump(mode="json")
            self._write(d)

    def get_run(self, run_id: str) -> PipelineRun | None:
        raw = self._read()["runs"].get(run_id)
        return PipelineRun.model_validate(raw) if raw else None

    def save_response(self, r: BuyerResponse) -> None:
        with self._lock:
            d = self._read()
            d["responses"].append(r.model_dump(mode="json"))
            self._write(d)

    def list_responses(self) -> list[BuyerResponse]:
        return [BuyerResponse.model_validate(x) for x in self._read()["responses"]]


class SupabaseRepository:
    """Document-style storage in the `documents` table (jsonb). Server-side key only."""

    def __init__(self, url: str, key: str, transport: httpx.BaseTransport | None = None):
        self._transport = transport
        self.base = url.rstrip("/") + "/rest/v1"
        self.h = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                  "Prefer": "resolution=merge-duplicates"}

    def _put(self, kind: str, id_: str, body: dict) -> None:
        with httpx.Client(timeout=20, transport=self._transport) as c:
            r = c.post(f"{self.base}/documents", headers=self.h, params={"on_conflict": "id"},
                       json={"id": id_, "kind": kind, "body": body})
        r.raise_for_status()

    def _get(self, kind: str, id_: str | None = None) -> list[dict]:
        params = {"kind": f"eq.{kind}", "select": "body"}
        if id_:
            params["id"] = f"eq.{id_}"
        with httpx.Client(timeout=20, transport=self._transport) as c:
            r = c.get(f"{self.base}/documents", headers=self.h, params=params)
        r.raise_for_status()
        return [row["body"] for row in r.json()]

    def save_project(self, p: Project) -> None:
        self._put("project", p.id, p.model_dump(mode="json"))

    def get_project(self, project_id: str) -> Project | None:
        rows = self._get("project", project_id)
        return Project.model_validate(rows[0]) if rows else None

    def list_projects(self) -> list[Project]:
        return [Project.model_validate(x) for x in self._get("project")]

    def save_run(self, r: PipelineRun) -> None:
        self._put("run", r.id, r.model_dump(mode="json"))

    def get_run(self, run_id: str) -> PipelineRun | None:
        rows = self._get("run", run_id)
        return PipelineRun.model_validate(rows[0]) if rows else None

    def save_response(self, r: BuyerResponse) -> None:
        self._put("response", f"{r.proposal_id}:{r.recorded_at.isoformat()}", r.model_dump(mode="json"))

    def list_responses(self) -> list[BuyerResponse]:
        return [BuyerResponse.model_validate(x) for x in self._get("response")]

def get_repository(settings: Settings | None = None) -> Repository:
    s = settings or get_settings()
    if s.storage_backend == "supabase" and s.supabase_url and s.supabase_service_key:
        return SupabaseRepository(s.supabase_url, s.supabase_service_key)
    return LocalJSONRepository(s.local_store_path)

"""v2 FROZEN handler runtime — what every agent handler receives.

    Handler = Callable[[TaskContext, Task], HandlerResult]

Handlers live in agents/ and are registered in agents/registry.py as HANDLERS: dict[kind, Handler].
The engine (core/engine.py) builds a TaskContext for each task it runs.

Rules for handlers
  * Read inputs ONLY through ctx.artifact(...) / ctx.project / task.params.
  * Write results ONLY through ctx.put(kind, key, model) — one artifact per logical result.
  * Report progress with ctx.log(message); never print.
  * Return HandlerResult(detail=..., new_tasks=[...]) for dynamic fan-out (e.g. discovery creates dossier tasks).
  * Raise an exception only for a genuine failure; the engine retries (max_attempts) and records the error.
  * Must work in mock mode (ctx.settings.is_mock) without any network access.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeVar

from pydantic import BaseModel

from core.config import Settings
from core.contracts import Artifact, HandlerResult, Job, Project, Task

if TYPE_CHECKING:  # avoid import cycles at runtime
    from integrations.fireworks import LLMClient
    from integrations.search import SearchAdapter
    from integrations.sources import SourceFetcher

M = TypeVar("M", bound=BaseModel)


@dataclass
class TaskContext:
    settings: Settings
    project: Project
    job: Job
    llm: LLMClient
    search: SearchAdapter
    fetcher: SourceFetcher
    # Injected by the engine:
    _get: Callable[[str, str], Artifact | None] = field(repr=False, default=None)
    _list: Callable[[str], list[Artifact]] = field(repr=False, default=None)
    _put: Callable[[str, str, dict[str, Any]], None] = field(repr=False, default=None)
    _log: Callable[[str, str], None] = field(repr=False, default=None)
    agent: str = ""
    task_key: str = ""

    # ----------------------------------------------------------------- reading
    def artifact(self, kind: str, key: str, model: type[M]) -> M | None:
        a = self._get(kind, key)
        return model.model_validate(a.data) if a else None

    def artifacts(self, kind: str, model: type[M]) -> dict[str, M]:
        return {a.key: model.model_validate(a.data) for a in self._list(kind)}

    # ----------------------------------------------------------------- writing
    def put(self, kind: str, key: str, value: BaseModel) -> None:
        self._put(kind, key, value.model_dump(mode="json"))

    def log(self, message: str, level: str = "info") -> None:
        self._log(message, level)


Handler = Callable[[TaskContext, Task], HandlerResult]

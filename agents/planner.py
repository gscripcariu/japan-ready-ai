"""Planner for the v2 engine. The job starts with Intake; every other task is created by fan-out."""
from __future__ import annotations

from agents.handlers._common import AGENT_NAMES
from core.contracts import Project, TaskSpec


def initial_tasks(project: Project) -> list[TaskSpec]:
    return [TaskSpec(key="intake", kind="intake", agent=AGENT_NAMES["intake"])]

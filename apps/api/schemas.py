"""v2 API request/response helpers. Domain and view models live in core/contracts.py."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    mode: Literal["mock", "live"]
    storage: Literal["local", "supabase"]
    model: str
    client_executes: bool = False
    live_ready: bool = False
    version: Literal["2"] = "2"


class ApproveProposalRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120, description="Name of the human who approved the letter.")
    subject_ja: str | None = Field(default=None, max_length=500)
    body_ja: str | None = Field(default=None, max_length=20000)


class RecordResponseRequest(BaseModel):
    outcome: Literal["positive", "neutral", "negative", "no_reply"]
    notes: str = Field(default="", max_length=5000)

"""API request/response shapes (domain models live in core/schemas.py)."""
from typing import Literal

from pydantic import BaseModel

from core.schemas import CompanyProfile


class CreateProjectRequest(BaseModel):
    company: CompanyProfile


class RecordResponseRequest(BaseModel):
    outcome: Literal["positive", "neutral", "negative", "no_reply"]
    notes: str = ""


class ApproveProposalRequest(BaseModel):
    subject_ja: str | None = None
    body_ja: str | None = None
    approved_by: str


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    mode: Literal["mock", "live"]
    storage: str
    search_provider: str
    model: str
    client_executes: bool = False
    live_ready: bool = False

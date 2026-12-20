"""Central configuration.

All settings come from environment variables (or a local `.env` file).
Nothing secret is ever hard-coded. See `.env.example` for every option.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Runtime mode -------------------------------------------------------
    # "mock": no external calls; deterministic, clearly-labelled illustrative data.
    # "live": real Fireworks inference + real web research.
    # "auto": live as soon as FIREWORKS_API_KEY is set, mock until then (used for the hosted app).
    jra_mode: Literal["mock", "live", "auto"] = "mock"

    # --- Fireworks inference (application runtime, NOT Nexus) ---------------
    fireworks_api_key: str = ""
    fireworks_base_url: str = "https://api.fireworks.ai/inference/v1"
    # Choose any Fireworks serverless model that supports JSON-schema output.
    fireworks_model: str = "accounts/fireworks/models/kimi-k3p1-pro"
    # Optional stronger model for Japanese writing; falls back to fireworks_model.
    fireworks_model_localization: str = ""
    fireworks_timeout_s: float = 90.0
    fireworks_max_retries: int = 2
    # Floor for max_tokens on every call (reasoning models spend tokens thinking first).
    fireworks_min_max_tokens: int = 16000

    # --- Web research ------------------------------------------------------
    search_provider: Literal["none", "tavily", "brave", "serper", "seed"] = "seed"
    search_api_key: str = ""
    seed_prospects_file: str = "data/seeds/prospects.json"
    http_user_agent: str = "JapanReadyAI-Research/0.1 (+contact: projects@example.com)"
    fetch_timeout_s: float = 20.0
    max_prospects: int = 20
    max_dossiers: int = 10

    # --- Storage -----------------------------------------------------------
    storage_backend: Literal["local", "supabase"] = "local"
    local_store_path: str = "data/local_store.json"
    supabase_url: str = ""
    supabase_service_key: str = ""

    # --- API ---------------------------------------------------------------
    cors_origins: str = "http://localhost:3000"
    cors_origin_regex: str = ""  # e.g. ^https://japan-ready-ai(-[a-z0-9-]+)?\.vercel\.app$ for Vercel preview URLs
    # Serverless hosts (Vercel) may stop work once a response is sent. With client_executes=true the
    # browser keeps one long POST /runs/{id}/execute open while it polls GET /runs/{id} for progress.
    client_executes: bool = False
    api_key: str = ""  # optional shared secret for the demo API ("X-API-Key" header)
    max_runs_per_hour: int = 30  # protects Fireworks credits on a public demo; 0 disables the limit

    @property
    def is_mock(self) -> bool:
        if self.jra_mode == "auto":
            return not self.fireworks_api_key
        return self.jra_mode == "mock"

    @property
    def effective_mode(self) -> str:
        return "mock" if self.is_mock else "live"


@lru_cache
def get_settings() -> Settings:
    from core.hosting import apply_hosting_defaults
    apply_hosting_defaults()
    return Settings()

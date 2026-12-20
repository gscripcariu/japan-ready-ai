"""Web search adapters used for buyer discovery.

The product NEVER invents companies. Prospects can only come from:
  1. a search provider's real results (Tavily, Brave or Serper), or
  2. a human-curated seed file (data/seeds/prospects.json) — the safest option
     for a demo, because every company in it was checked by a person.

Adapters return `SearchResult` objects; the Buyer Discovery agent may only keep
candidates whose URL appears in these results (see agents/buyer_discovery.py).

Provider request formats follow each provider's public docs at the time of
writing; confirm against the current docs before relying on them.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import httpx

from core.config import Settings, get_settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    provider: str
    # Optional hints a curated seed may carry:
    channel_type: str | None = None
    location: str | None = None


class SearchAdapter:
    name = "base"

    def search(self, query: str, max_results: int = 10) -> list[SearchResult]:  # pragma: no cover
        raise NotImplementedError


class NoSearch(SearchAdapter):
    name = "none"

    def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        return []


class SeedFileSearch(SearchAdapter):
    """Reads human-verified prospects from a JSON file. Ignores the query text."""

    name = "seed"

    def __init__(self, path: str):
        p = Path(path)
        # Relative paths are resolved against the repository root, so it works from any working directory
        # (serverless hosts do not start in the project folder).
        self.path = p if p.is_absolute() or p.exists() else Path(__file__).resolve().parents[1] / p

    def search(self, query: str, max_results: int = 20) -> list[SearchResult]:
        if not self.path.exists():
            log.warning("Seed file %s not found", self.path)
            return []
        rows = json.loads(self.path.read_text(encoding="utf-8")).get("prospects", [])
        out = []
        for r in rows[:max_results]:
            if not r.get("url") or not r.get("name"):
                continue
            out.append(SearchResult(
                title=r["name"], url=r["url"], snippet=r.get("why", ""), provider="seed",
                channel_type=r.get("channel_type"), location=r.get("location"),
            ))
        return out


class TavilySearch(SearchAdapter):
    name = "tavily"

    def __init__(self, api_key: str, timeout: float):
        self.api_key, self.timeout = api_key, timeout

    def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        r = httpx.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"query": query, "max_results": max_results, "search_depth": "basic"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        return [SearchResult(x.get("title", ""), x["url"], x.get("content", "")[:400], self.name)
                for x in r.json().get("results", []) if x.get("url")]


class BraveSearch(SearchAdapter):
    name = "brave"

    def __init__(self, api_key: str, timeout: float):
        self.api_key, self.timeout = api_key, timeout

    def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        r = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": max_results},
            headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        results = r.json().get("web", {}).get("results", [])
        return [SearchResult(x.get("title", ""), x["url"], x.get("description", "")[:400], self.name)
                for x in results if x.get("url")]


class SerperSearch(SearchAdapter):
    name = "serper"

    def __init__(self, api_key: str, timeout: float):
        self.api_key, self.timeout = api_key, timeout

    def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        r = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": self.api_key},
            json={"q": query, "num": max_results, "gl": "jp"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        return [SearchResult(x.get("title", ""), x["link"], x.get("snippet", "")[:400], self.name)
                for x in r.json().get("organic", []) if x.get("link")]


def get_search_adapter(settings: Settings | None = None) -> SearchAdapter:
    s = settings or get_settings()
    if s.search_provider == "seed":
        return SeedFileSearch(s.seed_prospects_file)
    if s.search_provider in {"tavily", "brave", "serper"} and not s.search_api_key:
        log.warning("SEARCH_API_KEY missing; falling back to the seed file")
        return SeedFileSearch(s.seed_prospects_file)
    if s.search_provider == "tavily":
        return TavilySearch(s.search_api_key, s.fetch_timeout_s)
    if s.search_provider == "brave":
        return BraveSearch(s.search_api_key, s.fetch_timeout_s)
    if s.search_provider == "serper":
        return SerperSearch(s.search_api_key, s.fetch_timeout_s)
    return NoSearch()

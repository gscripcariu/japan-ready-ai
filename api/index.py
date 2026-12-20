"""Vercel entry point: the FastAPI app serves every /api/* request (see vercel.json)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI  # noqa: E402

from apps.api.main import app as api  # noqa: E402

_inner = FastAPI(docs_url=None, redoc_url=None)
_inner.mount("/api", api)


async def app(scope, receive, send):
    """vercel.json has trailingSlash: true (the static site needs it), so Vercel sends /api/x/.
    FastAPI would redirect that back to /api/x, which loops. Strip the slash before routing."""
    if scope["type"] in ("http", "websocket"):
        path = scope.get("path", "")
        if len(path) > 1 and path.endswith("/") and path.rstrip("/") not in ("", "/api"):
            scope = dict(scope, path=path.rstrip("/"), raw_path=path.rstrip("/").encode())
    await _inner(scope, receive, send)

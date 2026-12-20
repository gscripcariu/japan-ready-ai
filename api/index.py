"""Vercel entry point: the FastAPI app serves every /api/* request (see vercel.json)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI  # noqa: E402

from apps.api.main import app as api  # noqa: E402

app = FastAPI(docs_url=None, redoc_url=None)
app.mount("/api", api)

"""Single-server entry point: the API under /api and the static website at /.

Used by the Docker image for Hugging Face Spaces (or any container host):
    uvicorn server:app --host 0.0.0.0 --port 7860
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from apps.api.main import app as api

WEB = Path(__file__).resolve().parent / "web_dist"

app = FastAPI(title="Japan-Ready AI", docs_url=None, redoc_url=None)
app.mount("/api", api)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


if WEB.exists():
    # html=True serves /onboarding/ → onboarding/index.html (Next.js static export with trailingSlash).
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")

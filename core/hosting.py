"""Sensible defaults when running on hosted platforms, so a one-click import needs no settings.

Only non-secret values live here. Secrets (FIREWORKS_API_KEY, SUPABASE_SERVICE_KEY) are added by
the owner in the host's dashboard; until then the app runs in clearly-labelled demo mode.
Explicit environment variables always win over these defaults.
"""
import os

SUPABASE_PROJECT_URL = "https://klertlrbosdfhvevpghl.supabase.co"  # Supabase project "japan-ready-ai"

VERCEL_DEFAULTS = {
    "JRA_MODE": "auto",               # live as soon as FIREWORKS_API_KEY exists
    "CLIENT_EXECUTES": "true",        # serverless: the browser keeps the long analysis request open
    "SEARCH_PROVIDER": "seed",
    "STORAGE_BACKEND": "supabase",    # used once SUPABASE_SERVICE_KEY is set; /tmp file until then
    "SUPABASE_URL": SUPABASE_PROJECT_URL,
    "LOCAL_STORE_PATH": "/tmp/jra_store.json",
    "HTTP_USER_AGENT": "JapanReadyAI-Research/0.1 (+contact: projects@spacehub.ro)",
}


def apply_hosting_defaults() -> None:
    if os.environ.get("VERCEL") == "1":
        for key, value in VERCEL_DEFAULTS.items():
            os.environ.setdefault(key, value)

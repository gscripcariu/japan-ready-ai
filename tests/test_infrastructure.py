"""Fetcher, storage backends and background runs."""
import importlib
import json

import httpx
from fastapi.testclient import TestClient

from core.config import Settings
from core.demo import DEMO_COMPANY
from core.repository import LocalJSONRepository, SupabaseRepository
from core.schemas import BuyerResponse, Project
from integrations.sources import SourceFetcher, rank_company_links


def test_company_links_are_ranked_and_filtered():
    links = [("https://a.jp/recruit", "採用情報"), ("https://a.jp/company/", "会社概要"),
             ("https://other.jp/company", "会社概要"), ("https://a.jp/catalog.pdf", "商品カタログ products"),
             ("https://a.jp/products#top", "取扱商品 products")]
    ranked = rank_company_links(links, "a.jp")
    assert set(ranked) == {"https://a.jp/products", "https://a.jp/company/"}
    assert all("other.jp" not in u and not u.endswith(".pdf") and "recruit" not in u for u in ranked)


def test_shift_jis_pages_are_decoded_and_robots_is_cached():
    calls = {"robots": 0}
    html = '<html><head><meta charset="shift_jis"><title>会社概要</title></head><body>輸入食品の卸売</body></html>'

    def handler(req):
        if req.url.path == "/robots.txt":
            calls["robots"] += 1
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, content=html.encode("shift_jis"), headers={"content-type": "text/html"})

    f = SourceFetcher(Settings(), transport=httpx.MockTransport(handler))
    page = f.fetch("https://sjis.example.jp/")
    assert page.ok and "輸入食品の卸売" in page.text and page.title == "会社概要"
    assert f.fetch("https://sjis.example.jp/private/x").error == "disallowed by robots.txt"
    f.fetch("https://sjis.example.jp/again")
    assert calls["robots"] == 1


def test_local_repository_round_trip(tmp_path):
    repo = LocalJSONRepository(str(tmp_path / "s.json"))
    p = Project(company=DEMO_COMPANY)
    repo.save_project(p)
    assert repo.get_project(p.id).company.name == DEMO_COMPANY.name
    repo.save_response(BuyerResponse(proposal_id="op_1", outcome="positive"))
    assert repo.list_responses()[0].outcome == "positive"


def test_supabase_repository_uses_rest_upserts():
    store: dict[str, dict] = {}

    def handler(req):
        assert req.headers["apikey"] == "svc"
        if req.method == "POST":
            row = json.loads(req.content)
            store[row["id"]] = row
            assert req.url.params["on_conflict"] == "id"
            return httpx.Response(201)
        kind = req.url.params["kind"].removeprefix("eq.")
        wanted = req.url.params.get("id", "").removeprefix("eq.")
        rows = [{"body": r["body"]} for r in store.values() if r["kind"] == kind and (not wanted or r["id"] == wanted)]
        return httpx.Response(200, json=rows)

    repo = SupabaseRepository("https://x.supabase.co", "svc", transport=httpx.MockTransport(handler))
    p = Project(company=DEMO_COMPANY)
    repo.save_project(p)
    assert repo.get_project(p.id).id == p.id and len(repo.list_projects()) == 1
    assert repo.get_project("missing") is None


def test_background_run_is_pollable(tmp_path, monkeypatch):
    monkeypatch.setenv("JRA_MODE", "mock")
    monkeypatch.setenv("LOCAL_STORE_PATH", str(tmp_path / "bg.json"))
    from core import config
    config.get_settings.cache_clear()
    import apps.api.main as main
    importlib.reload(main)
    client = TestClient(main.app)
    project = client.post("/projects", json={"company": DEMO_COMPANY.model_dump(mode="json")}).json()
    started = client.post(f"/projects/{project['id']}/runs?wait=false").json()
    assert started["status"] == "running" and started["steps"] == []
    # TestClient executes background tasks after the response; the stored run is now complete.
    done = client.get(f"/runs/{started['id']}").json()
    assert done["status"] == "completed" and done["finished_at"]
    assert client.get(f"/projects/{project['id']}/runs").json()[0]["id"] == started["id"]


def test_serverless_client_executes_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("JRA_MODE", "auto")
    monkeypatch.setenv("FIREWORKS_API_KEY", "")
    monkeypatch.setenv("CLIENT_EXECUTES", "true")
    monkeypatch.setenv("LOCAL_STORE_PATH", str(tmp_path / "sl.json"))
    from core import config
    config.get_settings.cache_clear()
    import apps.api.main as main
    importlib.reload(main)
    client = TestClient(main.app)
    health = client.get("/health").json()
    assert health["mode"] == "mock" and health["client_executes"] and not health["live_ready"]
    project = client.post("/projects", json={"company": DEMO_COMPANY.model_dump(mode="json")}).json()
    run = client.post(f"/projects/{project['id']}/runs?wait=false").json()
    assert run["status"] == "running"
    assert client.get(f"/runs/{run['id']}").json()["steps"] == []        # nothing started on the server
    done = client.post(f"/runs/{run['id']}/execute").json()
    assert done["status"] == "completed"
    assert client.post(f"/runs/{run['id']}/execute").status_code == 409   # cannot run twice


def test_auto_mode_switches_on_the_key():
    assert Settings(jra_mode="auto", fireworks_api_key="").effective_mode == "mock"
    assert Settings(jra_mode="auto", fireworks_api_key="k").effective_mode == "live"


def test_vercel_defaults_and_entry_point(monkeypatch):
    for k in ("JRA_MODE", "CLIENT_EXECUTES", "STORAGE_BACKEND", "SUPABASE_URL", "LOCAL_STORE_PATH", "FIREWORKS_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("VERCEL", "1")
    from core import config
    config.get_settings.cache_clear()
    s = config.get_settings()
    assert s.client_executes and s.effective_mode == "mock" and s.supabase_url.endswith(".supabase.co")
    assert s.local_store_path.startswith("/tmp/")
    import api.index as entry
    client = TestClient(entry.app)
    assert client.get("/api/health").json()["client_executes"] is True
    config.get_settings.cache_clear()

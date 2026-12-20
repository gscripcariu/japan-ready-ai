from fastapi.testclient import TestClient


def test_vercel_entry_accepts_trailing_slash_without_redirect():
    from api.index import app

    c = TestClient(app)
    for path in ("/api/health", "/api/health/"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 200, (path, r.status_code)

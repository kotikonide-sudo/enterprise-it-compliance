"""Running without a reverse proxy: serving the console, and not trusting client-supplied forwarding headers."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request

from config import settings
from middleware.rate_limiter import _client_ip
from utils.spa import mount_frontend


def _request(headers: dict) -> Request:
    return Request({"type": "http", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
                    "client": ("203.0.113.7", 50000)})


def test_forwarded_for_ignored_unless_trusted(monkeypatch):
    req = _request({"X-Forwarded-For": "1.2.3.4"})
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", False)
    assert _client_ip(req) == "203.0.113.7"
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", True)
    assert _client_ip(req) == "1.2.3.4"


def test_spa_serving(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>shell</html>")
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("nope")

    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    mount_frontend(app, str(tmp_path))
    c = TestClient(app)

    assert c.get("/api/ping").json() == {"ok": True}
    assert c.get("/api/missing").status_code == 404
    r = c.get("/assets/app-abc123.js")
    assert r.text == "console.log(1)" and "immutable" in r.headers["cache-control"]
    r = c.get("/endpoints/12")  # client-side route
    assert r.text == "<html>shell</html>" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "nope" not in c.get("/..%2Fsecret.txt").text
    assert "nope" not in c.get("/assets/..%2F..%2Fsecret.txt").text

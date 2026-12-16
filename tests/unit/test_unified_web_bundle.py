from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.security_headers_mw import SecurityHeadersMiddleware
from app.web_bundle import mount_web_bundle


def test_bundle_and_api_keep_separate_content_policies(tmp_path):
    for name in ("assets", "icons"):
        (tmp_path / name).mkdir()
    (tmp_path / "index.html").write_text("<h1>Test bundle</h1>")
    (tmp_path / "assets" / "fixture.js").write_text("console.log('fixture')")
    (tmp_path / "privacy.html").write_text("<h1>Privacy</h1>")
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_api_route("/api/v1/example", lambda: {"ok": True})
    mount_web_bundle(app, tmp_path)
    c = TestClient(app)
    for path in ("/", "/register", "/status"):
        response = c.get(path)
        assert response.status_code == 200
        assert response.headers["content-security-policy"] == "frame-ancestors 'none'"
        assert "microphone=(self)" in response.headers["permissions-policy"]
    assert c.get("/assets/fixture.js").status_code == 200
    assert c.get("/privacy.html").status_code == 200
    assert c.get("/api/v1/missing").status_code == 404
    assert "default-src 'none'" in c.get("/api/v1/example").headers["content-security-policy"]

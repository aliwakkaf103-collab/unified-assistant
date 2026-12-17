from http.cookies import SimpleCookie

from fastapi import Response
from app.auth_api import _clear_auth_cookies, _set_browser_session_generation


def test_generation_cookie_is_a_non_secret_hint_with_the_root_scope_and_session_policy():
    response = Response()
    _set_browser_session_generation(response, "a" * 32)
    cookie = SimpleCookie(response.headers["set-cookie"])["a30_browser_session_generation"]
    assert cookie.value == "a" * 32 and cookie["path"] == "/" and not cookie["httponly"]
    assert cookie["samesite"] and int(cookie["max-age"]) > 0


def test_refresh_hint_does_not_echo_invalid_cookie_values_and_logout_expires_it():
    response = Response()
    _set_browser_session_generation(response, "fixture-invalid")
    assert not response.headers.getlist("set-cookie")
    _clear_auth_cookies(response)
    cleared = next(h for h in response.headers.getlist("set-cookie") if h.startswith("a30_browser_session_generation="))
    cookie = SimpleCookie(cleared)["a30_browser_session_generation"]
    assert cookie.value == "" and cookie["max-age"] == "0" and cookie["path"] == "/"


def test_real_session_issuance_rotation_and_logout_preserve_the_marker_contract(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.db import init_db
    from app.main import app

    db_url = f"sqlite:///{tmp_path / 'browser-session-fixture.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    init_db(db_url)
    credentials = {"email": "generation-fixture@example.test", "password": "Synthetic-auth-test-2026!"}
    name = "a30_browser_session_generation"
    with TestClient(app, base_url="https://testserver") as client:
        registered = client.post("/api/v1/auth/register", json={
            **credentials, "display_name": "Generation fixture", "tenant_name": "Generation fixture", "tenant_slug": "gen-fixture",
        })
        assert registered.status_code == 201
        login = client.post("/api/v1/auth/session", json=credentials)
        generation = client.cookies.get(name)
        assert login.status_code == 200 and generation and len(generation) == 32
        assert generation not in login.text
        refreshed = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": client.cookies.get("ai_csrf_token")})
        assert refreshed.status_code == 200 and client.cookies.get(name) == generation
        assert client.get("/api/v1/me").status_code == 200
        signed_out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": client.cookies.get("ai_csrf_token")})
        assert signed_out.status_code == 200 and client.cookies.get(name) is None
        login_again = client.post("/api/v1/auth/session", json=credentials)
        assert login_again.status_code == 200 and client.cookies.get(name) not in (generation, None)

"""W12: a30_session_hint mirrors ai_access_token set/clear so logged-out boots can skip
the /me + /users/me/preferences + /auth/refresh 401 chain. The hint is UX-only."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI, Response  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.session_hint_mw import register_session_hint  # noqa: E402


def _make_app() -> FastAPI:
    app = FastAPI()
    register_session_hint(app)

    @app.get("/login-like")
    def login_like(response: Response) -> dict:
        response.set_cookie("ai_access_token", "tok", max_age=3600, path="/", httponly=True)
        return {"ok": True}

    @app.get("/logout-like")
    def logout_like(response: Response) -> dict:
        response.delete_cookie("ai_access_token", path="/")
        return {"ok": True}

    @app.get("/unrelated")
    def unrelated() -> dict:
        return {"ok": True}

    return app


def _set_cookies(resp) -> list[str]:
    return resp.headers.get_list("set-cookie")


class TestSessionHintMiddleware(unittest.TestCase):
    def test_access_cookie_set_adds_hint(self) -> None:
        c = TestClient(_make_app())
        hints = [v for v in _set_cookies(c.get("/login-like")) if v.startswith("a30_session_hint=")]
        self.assertEqual(len(hints), 1)
        hint = hints[0]
        self.assertIn(f"Max-Age={settings.refresh_token_ttl_seconds}", hint)
        self.assertIn("Path=/", hint)
        self.assertNotIn("HttpOnly", hint)  # must stay JS-readable
        if settings.effective_cookie_secure:
            self.assertIn("Secure", hint)

    def test_access_cookie_delete_removes_hint(self) -> None:
        c = TestClient(_make_app())
        hints = [v for v in _set_cookies(c.get("/logout-like")) if v.startswith("a30_session_hint=")]
        self.assertEqual(len(hints), 1)
        self.assertIn("Max-Age=0", hints[0])

    def test_unrelated_response_gets_no_hint(self) -> None:
        c = TestClient(_make_app())
        hints = [v for v in _set_cookies(c.get("/unrelated")) if v.startswith("a30_session_hint=")]
        self.assertEqual(hints, [])


if __name__ == "__main__":
    unittest.main()

"""Embedding failures: no key/URL leak, and a clean 502 instead of a bare 500.

Found 2026-12-03: knowledge writes (document upload, memory create) returned 500 in
production. Separately, the Gemini adapter put the API key in the URL query and the
document pipeline stored str(exc) (which includes that URL) in documents.error_detail,
which GET /documents returns to the tenant.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402

from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
import httpx  # noqa: E402
from unittest.mock import patch  # noqa: E402
import providers.embeddings as emb_mod  # noqa: E402


class TestEmbeddingFailures(unittest.TestCase):
    # The whole suite runs in one process against one IP, and auth endpoints
    # share a 20-requests/minute window. Use a single register+login for both
    # tests and hand a clean window back to sibling modules afterwards.
    @classmethod
    def setUpClass(cls) -> None:
        # DATABASE_URL is read dynamically per connection, so scope the
        # override to this test class and restore it afterwards; mutating
        # the shared env at import time breaks sibling test modules.
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "emb-fail"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Chat",
                "tenant_name": "Chat WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _new_conversation(self) -> str:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        self.assertTrue(projects)
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        return conv.json()["data"]["id"]

    SECRET = "AIzaSyTESTSECRETKEY1234567890"

    @staticmethod
    def _client_factory(status: int, seen: list):
        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(status, json={"error": {"code": status, "message": "model not found for this key", "status": "NOT_FOUND"}})

        real = httpx.Client

        def factory(*a, **kw):
            kw["transport"] = httpx.MockTransport(handler)
            return real(*a, **kw)

        return factory

    def _env(self):
        return patch.dict(os.environ, {"EMBEDDING_PROVIDER": "gemini", "GEMINI_API_KEY": self.SECRET})

    def test_key_goes_in_header_not_url(self) -> None:
        seen: list = []
        with patch.object(emb_mod.httpx, "Client", self._client_factory(404, seen)):
            p = emb_mod.GeminiEmbeddingProvider(api_key=self.SECRET)
            with self.assertRaises(emb_mod.EmbeddingProviderError):
                p.embed_text("hello")
            with self.assertRaises(emb_mod.EmbeddingProviderError):
                p.embed_texts(["a", "b"])
        self.assertTrue(seen)
        for req in seen:
            self.assertNotIn(self.SECRET, str(req.url))
            self.assertEqual(req.headers.get("x-goog-api-key"), self.SECRET)

    def test_provider_error_message_has_no_key_or_url(self) -> None:
        with patch.object(emb_mod.httpx, "Client", self._client_factory(404, [])):
            with self.assertRaises(emb_mod.EmbeddingProviderError) as cm:
                emb_mod.GeminiEmbeddingProvider(api_key=self.SECRET).embed_text("hello")
        msg = str(cm.exception)
        self.assertIn("HTTP 404", msg)
        self.assertNotIn(self.SECRET, msg)
        self.assertNotIn("http", msg.lower().replace("(http 404)", ""))

    def test_scrub_secrets(self) -> None:
        raw = f"Client error for url 'https://g.example/v1:embed?key={self.SECRET}&x=1' Bearer abc.def-1"
        out = emb_mod.scrub_secrets(raw)
        self.assertNotIn(self.SECRET, out)
        self.assertNotIn("abc.def-1", out)

    def test_memory_create_returns_502_not_500_and_leaks_nothing(self) -> None:
        c = self.client
        with self._env(), patch.object(emb_mod.httpx, "Client", self._client_factory(404, [])):
            r = c.post("/api/v1/memory/items", json={"subject": "s", "content": "a fact", "category": "preference", "memory_type": "semantic", "source": "test"}, headers=self.headers)
        self.assertEqual(r.status_code, 502, r.text)
        self.assertEqual(r.json()["error"]["code"], "UPSTREAM_ERROR")
        self.assertNotIn(self.SECRET, r.text)

    def test_document_upload_failure_is_502_and_error_detail_has_no_key(self) -> None:
        import base64

        c = self.client
        project_id = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"][0]["id"]
        payload = {"project_id": project_id, "filename": "note.txt", "mime_type": "text/plain", "content_base64": base64.b64encode(b"hello world " * 20).decode()}
        with self._env(), patch.object(emb_mod.httpx, "Client", self._client_factory(404, [])):
            r = c.post("/api/v1/documents/upload", json=payload, headers=self.headers)
        self.assertEqual(r.status_code, 502, r.text)
        self.assertNotIn(self.SECRET, r.text)
        listing = c.get("/api/v1/documents", headers=self.headers)
        self.assertEqual(listing.status_code, 200)
        self.assertNotIn(self.SECRET, listing.text)
        failed = [d for d in listing.json()["data"]["items"] if d.get("status") == "failed"]
        self.assertTrue(failed)
        self.assertIn("HTTP 404", str(failed[0].get("error_detail")))


if __name__ == "__main__":
    unittest.main()

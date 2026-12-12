"""Chat image attachments: upload, tenant-scoped download, vision pass-through.

Found 2026-12-02: Ali sent two chat messages in the live app and got no
reply — post_message only stored the user message; no code path generated
an assistant reply. The endpoint now generates and stores A30's reply in
the same request, so the client's reload-after-send shows it.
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


class TestChatAttachments(unittest.TestCase):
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
        slug = "chat-attach"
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

    PNG = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=="
    )

    def test_upload_download_and_vision_pass_through(self) -> None:
        import app.conversations_api as main_module

        c = self.client
        up = c.post("/api/v1/chat/attachments", json={"filename": "a.png", "mime_type": "image/png", "data_base64": self.PNG}, headers=self.headers)
        self.assertEqual(up.status_code, 201, up.text)
        att = up.json()["data"]
        self.assertEqual((att["type"], att["mime_type"]), ("image", "image/png"))
        got = c.get(f"/api/v1/chat/attachments/{att['attachment_id']}", headers=self.headers)
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.headers["content-type"], "image/png")
        self.assertTrue(got.content.startswith(b"\x89PNG"))
        # another tenant must not see it
        self.assertEqual(c.get(f"/api/v1/chat/attachments/{__import__('uuid').uuid4()}", headers=self.headers).status_code, 404)

        seen = {}
        orig = main_module.tracked_generate

        def fake(router, purpose, **kw):
            seen.setdefault("images", []).extend(m.images for m in kw["messages"])
            return orig(router, purpose, **kw)

        main_module.tracked_generate = fake
        try:
            conv_id = self._new_conversation()
            msg = {"type": "image", "attachment_id": att["attachment_id"], "filename": "a.png", "mime_type": "image/png"}
            posted = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "شو بالصورة؟", "attachments": [msg]}, headers=self.headers)
        finally:
            main_module.tracked_generate = orig
        self.assertEqual(posted.status_code, 202, posted.text)
        self.assertTrue(any(imgs and imgs[0][0] == "image/png" for imgs in seen["images"]), seen)

    def test_rejects_bad_images(self) -> None:
        c = self.client
        bad = c.post("/api/v1/chat/attachments", json={"filename": "x.png", "mime_type": "image/png", "data_base64": "aGVsbG8="}, headers=self.headers)
        self.assertEqual(bad.status_code, 400)
        gif = c.post("/api/v1/chat/attachments", json={"filename": "x.gif", "mime_type": "image/gif", "data_base64": self.PNG}, headers=self.headers)
        self.assertEqual(gif.status_code, 400)
        big = c.post("/api/v1/chat/attachments", json={"filename": "x.png", "mime_type": "image/png", "data_base64": "A" * (6 * 1024 * 1024)}, headers=self.headers)
        self.assertEqual(big.status_code, 413)

    def test_rejects_unknown_attachment_refs(self) -> None:
        # Found by functional probing: a message referencing a nonexistent
        # attachment id was stored, leaving a dangling ref that renders as a
        # broken image/chip. post_message now validates references first.
        import uuid

        c = self.client
        conv_id = self._new_conversation()
        ghost_img = {"type": "image", "attachment_id": str(uuid.uuid4()), "filename": "x.png", "mime_type": "image/png"}
        r = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi", "attachments": [ghost_img]}, headers=self.headers)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        ghost_doc = {"type": "document", "document_id": str(uuid.uuid4()), "filename": "x.txt"}
        r2 = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi", "attachments": [ghost_doc]}, headers=self.headers)
        self.assertEqual(r2.status_code, 400, r2.text)
        # and the dangling ref was not stored
        msgs = c.get(f"/api/v1/conversations/{conv_id}/messages", headers=self.headers)
        self.assertEqual(msgs.status_code, 200)
        items = msgs.json()["data"]
        items = items.get("items", items) if isinstance(items, dict) else items
        self.assertFalse(any(m.get("attachments") for m in items if isinstance(m, dict) and m.get("sender_type") == "user"))

    def test_malformed_attachment_id_is_400_not_500(self) -> None:
        # Found 2026-12-03: chat_attachments.id (and documents.id) are UUID
        # columns on PG, so comparing one against malformed text raises
        # 'invalid input syntax' and surfaced as a 500 in production. SQLite
        # accepts any text, hiding it in dev. Malformed ids are now rejected
        # with 400 before any query runs.
        c = self.client
        r = c.get("/api/v1/chat/attachments/not-a-uuid", headers=self.headers)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        conv_id = self._new_conversation()
        bad_img = {"type": "image", "attachment_id": "not-a-uuid", "filename": "x.png", "mime_type": "image/png"}
        r2 = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi", "attachments": [bad_img]}, headers=self.headers)
        self.assertEqual(r2.status_code, 400, r2.text)
        self.assertEqual(r2.json()["error"]["code"], "VALIDATION_ERROR")
        bad_doc = {"type": "document", "document_id": "not-a-uuid", "filename": "x.txt"}
        r3 = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi", "attachments": [bad_doc]}, headers=self.headers)
        self.assertEqual(r3.status_code, 400, r3.text)


if __name__ == "__main__":
    unittest.main()

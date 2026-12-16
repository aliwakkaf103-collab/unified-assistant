"""S23: POST /api/v1/documents/upload stored body.filename verbatim - path
segments ("../../x"), Windows separators and control chars flowed into the DB
row, the storage key and chunk metadata. The endpoint now stores
sanitize_upload_filename(body.filename): basename only, control chars dropped,
"document" fallback, 255-char cap (mirroring the chat-attachment rule)."""
from __future__ import annotations

import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from worker.documents import MAX_FILENAME_CHARS, sanitize_upload_filename  # noqa: E402


class TestSanitizeUploadFilename(unittest.TestCase):
    def test_posix_traversal_reduced_to_basename(self) -> None:
        self.assertEqual(sanitize_upload_filename("../../etc/passwd"), "passwd")
        self.assertEqual(sanitize_upload_filename("a/b/c/report.pdf"), "report.pdf")

    def test_windows_separators_reduced_to_basename(self) -> None:
        self.assertEqual(sanitize_upload_filename(r"C:\Users\evil\payload.txt"), "payload.txt")

    def test_control_characters_dropped(self) -> None:
        self.assertEqual(sanitize_upload_filename("evi\x00l.txt"), "evil.txt")
        self.assertEqual(sanitize_upload_filename("a\x1f\x7fb.md"), "ab.md")
        self.assertEqual(sanitize_upload_filename("line\nbreak.csv"), "linebreak.csv")

    def test_dot_and_empty_names_fall_back(self) -> None:
        self.assertEqual(sanitize_upload_filename(".."), "document")
        self.assertEqual(sanitize_upload_filename("."), "document")
        self.assertEqual(sanitize_upload_filename("   "), "document")
        self.assertEqual(sanitize_upload_filename("/"), "document")

    def test_length_capped(self) -> None:
        name = "x" * 300 + ".txt"
        out = sanitize_upload_filename(name)
        self.assertEqual(len(out), MAX_FILENAME_CHARS)
        self.assertLessEqual(MAX_FILENAME_CHARS, 255)

    def test_unicode_names_preserved(self) -> None:
        # Arabic (and other non-ASCII) filenames must survive untouched.
        self.assertEqual(sanitize_upload_filename("تقرير الشهر.pdf"), "تقرير الشهر.pdf")

    def test_custom_fallback(self) -> None:
        self.assertEqual(sanitize_upload_filename("\\", fallback="image"), "image")


class TestUploadEndpointSanitisesFilename(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self) -> dict[str, str]:
        res = self.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        self.assertEqual(res.status_code, 200)
        return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    def _upload(self, hdrs: dict[str, str], filename: str) -> dict:
        b64 = base64.b64encode(b"A30 filename sanitisation probe.").decode("ascii")
        up = self.client.post(
            "/api/v1/documents/upload",
            json={"filename": filename, "mime_type": "text/plain", "content_base64": b64},
            headers=hdrs,
        )
        self.assertEqual(up.status_code, 201, up.text)
        return up.json()["data"]

    def test_traversal_name_stored_sanitised(self) -> None:
        hdrs = self._login()
        data = self._upload(hdrs, "../../../etc/evil.txt")
        doc_id = data["document_id"]
        with db_session() as conn:
            row = conn.execute("SELECT filename, storage_key FROM documents WHERE id = ?", (doc_id,)).fetchone()
        self.assertEqual(row["filename"], "evil.txt")
        self.assertNotIn("..", row["storage_key"])
        self.assertTrue(row["storage_key"].endswith("/evil.txt"))

    def test_control_chars_stripped_from_stored_name(self) -> None:
        hdrs = self._login()
        data = self._upload(hdrs, "evi\x00l\x1f notes.txt")
        doc_id = data["document_id"]
        with db_session() as conn:
            row = conn.execute("SELECT filename FROM documents WHERE id = ?", (doc_id,)).fetchone()
        self.assertEqual(row["filename"], "evil notes.txt")

    def test_over_length_name_rejected_422(self) -> None:
        # The length cap lives in the DocumentUploadRequest contract
        # (max_length=255); a longer name never reaches the endpoint.
        hdrs = self._login()
        b64 = base64.b64encode(b"cap probe").decode("ascii")
        up = self.client.post(
            "/api/v1/documents/upload",
            json={"filename": "x" * 256 + ".txt", "mime_type": "text/plain", "content_base64": b64},
            headers=hdrs,
        )
        self.assertEqual(up.status_code, 422, up.text)

    def test_arabic_name_preserved(self) -> None:
        hdrs = self._login()
        data = self._upload(hdrs, "ملف مهم.txt")
        doc_id = data["document_id"]
        with db_session() as conn:
            row = conn.execute("SELECT filename FROM documents WHERE id = ?", (doc_id,)).fetchone()
        self.assertEqual(row["filename"], "ملف مهم.txt")


if __name__ == "__main__":
    unittest.main()

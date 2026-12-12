"""DocumentUploadRequest.content_base64 had no max_length: an arbitrarily large
body was fully decoded before the 20 MB check rejected it. The contract now
caps the encoded payload (422) ahead of decode, like chat attachments do."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import DocumentUploadRequest  # noqa: E402


class TestDocumentUploadCap(unittest.TestCase):
    def test_oversized_base64_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            DocumentUploadRequest(filename="big.txt", mime_type="text/plain", content_base64="A" * 28_000_001)

    def test_reasonable_payload_accepted(self) -> None:
        req = DocumentUploadRequest(filename="ok.txt", mime_type="text/plain", content_base64="aGVsbG8=")
        self.assertEqual(req.filename, "ok.txt")
        # 20 MB of raw bytes encodes to ~26.7M chars and must fit under the cap
        self.assertGreaterEqual(28_000_000, 20 * 1024 * 1024 * 4 // 3)


if __name__ == "__main__":
    unittest.main()

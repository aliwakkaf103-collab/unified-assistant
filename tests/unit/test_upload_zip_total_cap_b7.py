"""B7 pass 2: an OOXML upload cannot declare gigabytes in total or thousands of entries."""
from __future__ import annotations

import io
import sys
import unittest
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.documents import DocumentSecurityError, validate_uploaded_bytes  # noqa: E402

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _docx(extra: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "<w/>")
        for name, data in extra.items():
            z.writestr(name, data)
    return buf.getvalue()


class TestOoxmlTotalCap(unittest.TestCase):
    def test_many_large_entries_are_rejected(self):
        raw = _docx({f"word/pad{i}.bin": b"\0" * (30 * 1024 * 1024) for i in range(6)})  # 180 MB declared, ~200 KB on the wire
        self.assertLess(len(raw), 1024 * 1024)
        with self.assertRaises(DocumentSecurityError):
            validate_uploaded_bytes(raw, mime_type=DOCX, filename="a.docx")

    def test_too_many_entries_are_rejected(self):
        raw = _docx({f"word/e{i}.txt": b"x" for i in range(5100)})
        with self.assertRaises(DocumentSecurityError):
            validate_uploaded_bytes(raw, mime_type=DOCX, filename="a.docx")

    def test_ordinary_docx_still_passes(self):
        validate_uploaded_bytes(_docx({"word/media/a.bin": b"y" * 1000}), mime_type=DOCX, filename="a.docx")


if __name__ == "__main__":
    unittest.main()

"""S22: declared text mime types must not carry binary containers (magic bytes)."""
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
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _zip(name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(name, "x")
    return buf.getvalue()


class TestUploadSniff(unittest.TestCase):
    def _bad(self, raw: bytes, mime: str) -> None:
        with self.assertRaises(DocumentSecurityError):
            validate_uploaded_bytes(raw, mime_type=mime, filename="f")

    def test_binary_declared_as_text_rejected(self) -> None:
        for raw in (b"%PDF-1.4 hello", _zip("a.txt"), b"\x89PNG\r\n\x1a\nabc", b"\xff\xd8\xff\xe0abc", b"GIF89a....", b"\x1f\x8b\x08abc"):
            for mime in ("text/plain", "text/csv", "text/markdown"):
                self._bad(raw, mime)

    def test_pdf_docx_xlsx_cross_declared_rejected(self) -> None:
        self._bad(_zip("word/document.xml"), "application/pdf")
        self._bad(b"%PDF-1.4", DOCX)
        self._bad(_zip("word/document.xml"), XLSX)
        self._bad(_zip("xl/workbook.xml"), DOCX)

    def test_genuine_files_accepted(self) -> None:
        validate_uploaded_bytes(b"hello, world\n", mime_type="text/plain", filename="a.txt")
        validate_uploaded_bytes(b"a,b\n1,2\n", mime_type="text/csv", filename="a.csv")
        validate_uploaded_bytes(b"BMW notes are fine", mime_type="text/plain", filename="a.txt")
        validate_uploaded_bytes(b"%PDF-1.4\n%%EOF", mime_type="application/pdf", filename="a.pdf")
        validate_uploaded_bytes(_zip("word/document.xml"), mime_type=DOCX, filename="a.docx")
        validate_uploaded_bytes(_zip("xl/workbook.xml"), mime_type=XLSX, filename="a.xlsx")


if __name__ == "__main__":
    unittest.main()

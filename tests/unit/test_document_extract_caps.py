"""Extracted-text and container caps for PDF/DOCX/XLSX (memory + spend hole).

Found 2026-12-03: MAX_TEXT_CHARS was only enforced for TXT/MD/CSV. A 20 MB
upload of any OOXML/PDF type extracted without a total-text cap, and every
800-char chunk becomes an embedding API call — one crafted upload could
inflate memory (zip-bomb class) and burn unbounded embedding spend. Office
entries are now size-checked before decompression, spreadsheets are row-capped,
and every format's extracted text passes the same total cap.
"""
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

from worker.documents import (  # noqa: E402
    DocumentSecurityError,
    extract_segments,
    validate_uploaded_bytes,
)

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def make_docx(paragraphs: list[str]) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


class TestDocumentExtractCaps(unittest.TestCase):
    def test_docx_over_text_cap_rejected(self) -> None:
        import worker.documents as docs

        big = make_docx(["x" * 1000] * 300)  # 300k chars extracted
        old = docs.MAX_TEXT_CHARS
        docs.MAX_TEXT_CHARS = 100_000
        try:
            with self.assertRaises(DocumentSecurityError):
                extract_segments(big, mime_type=DOCX_MIME)
        finally:
            docs.MAX_TEXT_CHARS = old

    def test_docx_under_cap_extracts(self) -> None:
        small = make_docx(["hello", "world"])
        validate_uploaded_bytes(small, mime_type=DOCX_MIME, filename="ok.docx")
        segs, pages = extract_segments(small, mime_type=DOCX_MIME)
        self.assertEqual(pages, 1)
        self.assertIn("hello", segs[0].text)
        self.assertIn("world", segs[0].text)

    def test_zip_bomb_entry_rejected_before_decompress(self) -> None:
        import worker.documents as docs

        # a small valid docx whose word/document.xml declares a huge
        # decompressed size: validation must refuse without reading it
        big = make_docx(["y" * 2000] * 50)
        old = docs.MAX_OOXML_DECOMPRESSED_BYTES
        docs.MAX_OOXML_DECOMPRESSED_BYTES = 1_000
        try:
            with self.assertRaises(DocumentSecurityError) as ctx:
                validate_uploaded_bytes(big, mime_type=DOCX_MIME, filename="bomb.docx")
            self.assertIn("decompresses", str(ctx.exception))
        finally:
            docs.MAX_OOXML_DECOMPRESSED_BYTES = old

    def test_xlsx_row_cap(self) -> None:
        import worker.documents as docs
        import openpyxl

        buf = io.BytesIO()
        wb = openpyxl.Workbook()
        ws = wb.active
        for i in range(50):
            ws.append([f"row{i}", i])
        wb.save(buf)
        raw = buf.getvalue()
        validate_uploaded_bytes(raw, mime_type=XLSX_MIME, filename="rows.xlsx")

        old = docs.MAX_XLSX_ROWS
        docs.MAX_XLSX_ROWS = 10
        try:
            with self.assertRaises(DocumentSecurityError) as ctx:
                extract_segments(raw, mime_type=XLSX_MIME)
            self.assertIn("row limit", str(ctx.exception))
        finally:
            docs.MAX_XLSX_ROWS = old
        # under the real cap it extracts fine
        segs, sheets = extract_segments(raw, mime_type=XLSX_MIME)
        self.assertEqual(sheets, 1)
        self.assertIn("row0", segs[0].text)


if __name__ == "__main__":
    unittest.main()

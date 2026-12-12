from __future__ import annotations

import csv
import io
import json
import zipfile
from defusedxml import ElementTree as ET
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from app.db import db_session
from app.helpers import utc_now
from providers.embeddings import EmbeddingProvider, get_embedding_provider, scrub_secrets

MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB
MAX_TEXT_CHARS = 2_000_000
MAX_PDF_PAGES = 500
# OOXML containers are ZIPs: a 20 MB upload can decompress to gigabytes
# (zip bomb). Cap the decompressed size of the entries we read before
# reading them, and cap spreadsheet rows so a tiny XLSX cannot expand into
# millions of rows in memory.
MAX_OOXML_DECOMPRESSED_BYTES = 64 * 1024 * 1024  # 64 MB
MAX_XLSX_ROWS = 100_000
# Per-entry caps alone let one container declare many entries that add up to gigabytes, so the
# container as a whole is capped too (declared sizes, checked before anything is read).
MAX_OOXML_TOTAL_DECOMPRESSED_BYTES = 128 * 1024 * 1024  # 128 MB
MAX_OOXML_ENTRIES = 5_000

EXECUTABLE_MAGIC_PREFIXES = (
    b"MZ",              # Windows PE/EXE/DLL
    b"\x7fELF",         # Linux ELF
    b"\xfe\xed\xfa",    # Mach-O
    b"\xcf\xfa\xed\xfe",
    b"#!",              # Shell script shebang
)

# Signatures of binary containers that must never pass as a text document.
BINARY_SNIFF_SIGNATURES = (
    (b"%PDF-", "PDF"),
    (b"PK\x03\x04", "ZIP/Office"),
    (b"PK\x05\x06", "ZIP/Office"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "legacy Office (OLE)"),
    (b"\x89PNG\r\n\x1a\n", "PNG image"),
    (b"\xff\xd8\xff", "JPEG image"),
    (b"GIF87a", "GIF image"),
    (b"GIF89a", "GIF image"),
    (b"\x1f\x8b", "gzip archive"),
    (b"Rar!\x1a\x07", "RAR archive"),
    (b"7z\xbc\xaf\x27\x1c", "7z archive"),
    (b"BM", "BMP image"),
    (b"RIFF", "RIFF media"),
)

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain",
    "text/markdown",
    "text/csv",
}


class DocumentSecurityError(ValueError):
    pass


MAX_FILENAME_CHARS = 255


def sanitize_upload_filename(filename: str, *, fallback: str = "document") -> str:
    """Normalize a client-supplied upload filename before it is stored or
    embedded in a storage key.

    Mirrors the chat-attachment rule in main.py (strip, basename over both
    separator styles, fallback, 255-char cap) and additionally drops ASCII
    control characters, so a stored name is safe to persist, render and use
    in ``tenants/<id>/documents/<id>/<filename>``. Unicode letters (e.g.
    Arabic filenames) are preserved.
    """
    name = filename.strip().replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch >= " " and ch != "\x7f")
    if name in ("", ".", ".."):
        name = fallback
    return name[:MAX_FILENAME_CHARS]


@dataclass
class ExtractedSegment:
    text: str
    page_number: int | None = None
    section_title: str | None = None


def validate_uploaded_bytes(raw: bytes, *, mime_type: str, filename: str) -> None:
    if len(raw) == 0:
        raise DocumentSecurityError("Empty file is not allowed")
    if len(raw) > MAX_FILE_BYTES:
        raise DocumentSecurityError(f"File exceeds maximum allowed size ({MAX_FILE_BYTES} bytes)")
    if mime_type not in ALLOWED_MIME_TYPES:
        raise DocumentSecurityError(f"Unsupported mime_type: {mime_type}")

    for magic in EXECUTABLE_MAGIC_PREFIXES:
        if raw.startswith(magic):
            raise DocumentSecurityError("Executable or script payload rejected")

    lower_head = raw[:512].lower()
    if b"<script" in lower_head or b"javascript:" in lower_head:
        raise DocumentSecurityError("Active script content rejected")

    if mime_type == "application/pdf":
        if not raw.startswith(b"%PDF-"):
            raise DocumentSecurityError("Invalid PDF signature (magic bytes mismatch)")
    elif mime_type in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }:
        if not raw.startswith(b"PK\x03\x04"):
            raise DocumentSecurityError("Invalid Office OOXML ZIP signature")
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                names = set(zf.namelist())
                if mime_type.endswith("document") and "word/document.xml" not in names:
                    raise DocumentSecurityError("Corrupted DOCX: missing word/document.xml")
                if mime_type.endswith("sheet") and not any(n.startswith("xl/") for n in names):
                    raise DocumentSecurityError("Corrupted XLSX: missing xl/ entries")
                infos = zf.infolist()
                if len(infos) > MAX_OOXML_ENTRIES:
                    raise DocumentSecurityError(f"Office container has too many entries ({len(infos)})")
                if sum(i.file_size for i in infos) > MAX_OOXML_TOTAL_DECOMPRESSED_BYTES:
                    raise DocumentSecurityError("Office container decompresses to more than the allowed total size")
                for info in infos:
                    if info.file_size > MAX_OOXML_DECOMPRESSED_BYTES:
                        raise DocumentSecurityError(
                            f"Office entry {info.filename!r} decompresses to {info.file_size} bytes (limit {MAX_OOXML_DECOMPRESSED_BYTES})"
                        )
        except zipfile.BadZipFile as exc:
            raise DocumentSecurityError("Corrupted ZIP/Office container") from exc
    else:
        for sig, kind in BINARY_SNIFF_SIGNATURES:
            if raw.startswith(sig) and (sig not in (b"BM", b"RIFF") or b"\x00" in raw[:64]):
                raise DocumentSecurityError(
                    f"Content mismatch: declared {mime_type} but file is {kind} (magic bytes)"
                )
        if b"\x00" in raw:
            raise DocumentSecurityError("Binary NUL bytes found in text document")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentSecurityError("Text file must be valid UTF-8") from exc


def _enforce_text_cap(segments: list[ExtractedSegment]) -> None:
    """Every format, not just plain text: extracted text drives chunk count,
    and each chunk costs an embedding call, so uncapped extraction is both a
    memory and a spend hole (a 20 MB XLSX can hold millions of rows)."""
    total = sum(len(seg.text) for seg in segments)
    if total > MAX_TEXT_CHARS:
        raise DocumentSecurityError(f"Extracted text exceeds max char limit ({MAX_TEXT_CHARS})")


def extract_segments(raw: bytes, *, mime_type: str) -> tuple[list[ExtractedSegment], int]:
    if mime_type == "application/pdf":
        try:
            import pypdf
        except ImportError as exc:
            raise RuntimeError("pypdf is required to extract PDF documents") from exc
        # A malformed PDF (header but no xref, truncated, broken streams) is a client error:
        # surface it as DocumentSecurityError so the API returns 400 instead of a 500.
        try:
            reader = pypdf.PdfReader(io.BytesIO(raw))
            page_count = len(reader.pages)
        except Exception as exc:
            raise DocumentSecurityError("PDF is unreadable or malformed") from exc
        if page_count > MAX_PDF_PAGES:
            raise DocumentSecurityError(f"PDF exceeds max page limit ({MAX_PDF_PAGES})")
        segs: list[ExtractedSegment] = []
        try:
            for idx, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    segs.append(ExtractedSegment(text=txt, page_number=idx, section_title=f"Page {idx}"))
        except DocumentSecurityError:
            raise
        except Exception as exc:
            raise DocumentSecurityError("PDF text could not be extracted") from exc
        _enforce_text_cap(segs)
        return segs, page_count

    if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paras = []
        for p in root.findall(".//w:p", ns):
            line = "".join(t.text for t in p.findall(".//w:t", ns) if t.text).strip()
            if line:
                paras.append(line)
        segs_doc = [ExtractedSegment(text="\n".join(paras), page_number=1, section_title="Document Body")]
        _enforce_text_cap(segs_doc)
        return segs_doc, 1

    if mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            segs_xl: list[ExtractedSegment] = []
            rows_seen = 0
            for idx, sheet in enumerate(wb.worksheets, start=1):
                lines = []
                for row in sheet.iter_rows(values_only=True):
                    rows_seen += 1
                    if rows_seen > MAX_XLSX_ROWS:
                        raise DocumentSecurityError(f"Spreadsheet exceeds max row limit ({MAX_XLSX_ROWS})")
                    vals = [str(c) for c in row if c is not None]
                    if vals:
                        lines.append(" | ".join(vals))
                if lines:
                    segs_xl.append(ExtractedSegment(text="\n".join(lines), page_number=idx, section_title=sheet.title))
            _enforce_text_cap(segs_xl)
            return segs_xl, len(wb.worksheets)
        except ImportError:
            return [ExtractedSegment(text="[XLSX extracted without openpyxl]", page_number=1, section_title="Sheet1")], 1

    # TXT / MD / CSV
    text = raw.decode("utf-8")
    if len(text) > MAX_TEXT_CHARS:
        raise DocumentSecurityError(f"Text exceeds max char limit ({MAX_TEXT_CHARS})")
    if mime_type == "text/csv":
        reader = csv.reader(io.StringIO(text))
        rows = [" | ".join(r) for r in reader if any(cell.strip() for cell in r)]
        return [ExtractedSegment(text="\n".join(rows), page_number=1, section_title="CSV Table")], 1
    return [ExtractedSegment(text=text, page_number=1, section_title="Text")], 1


def chunk_segments(
    segments: list[ExtractedSegment],
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> list[dict[str, Any]]:
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")
    chunks: list[dict[str, Any]] = []
    step = chunk_size - chunk_overlap
    idx = 0
    for seg in segments:
        txt = seg.text.strip()
        if not txt:
            continue
        pos = 0
        while pos < len(txt):
            piece = txt[pos : pos + chunk_size].strip()
            if piece:
                chunks.append(
                    {
                        "chunk_index": idx,
                        "content": piece,
                        "page_number": seg.page_number,
                        "section_title": seg.section_title,
                        "untrusted_content": True,  # Guard against prompt injection in documents
                    }
                )
                idx += 1
            if pos + chunk_size >= len(txt):
                break
            pos += step
    return chunks


def process_document_bytes(
    *,
    tenant_id: str,
    document_id: str,
    raw_bytes: bytes,
    mime_type: str,
    filename: str,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
    embedding_provider: EmbeddingProvider | None = None,
) -> dict[str, Any]:
    provider = embedding_provider or get_embedding_provider()
    now = utc_now()

    with db_session(tenant_id=tenant_id) as conn:
        conn.execute(
            "UPDATE documents SET status = 'processing', progress_pct = 10, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, document_id, tenant_id),
        )

    try:
        validate_uploaded_bytes(raw_bytes, mime_type=mime_type, filename=filename)
        segments, page_count = extract_segments(raw_bytes, mime_type=mime_type)
        chunks = chunk_segments(segments, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        # Embed outside the DB session, batched when the provider supports it:
        # one API call per ~100 chunks instead of one per chunk (rate limits).
        texts = [ch["content"] for ch in chunks]
        batch_fn = getattr(provider, "embed_texts", None)
        if callable(batch_fn):
            embeddings = batch_fn(texts)
        else:
            embeddings = [provider.embed_text(t) for t in texts]
        if len(embeddings) != len(chunks):
            raise RuntimeError(f"embedding count mismatch: {len(embeddings)} for {len(chunks)} chunks")

        with db_session(tenant_id=tenant_id) as conn:
            # Idempotent cleanup before re-inserting chunks on retry
            conn.execute("DELETE FROM document_chunks WHERE tenant_id = ? AND document_id = ?", (tenant_id, document_id))
            conn.execute(
                "UPDATE documents SET progress_pct = 60, page_count = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (page_count, utc_now(), document_id, tenant_id),
            )

            for ch, emb in zip(chunks, embeddings):
                vec_val = json.dumps(emb.vector)
                meta = {
                    "filename": filename,
                    "untrusted_content": True,
                    "page_number": ch["page_number"],
                    "section_title": ch["section_title"],
                }
                conn.execute(
                    """
                    INSERT INTO document_chunks
                        (id, tenant_id, document_id, chunk_index, content, embedding, metadata, page_number, section_title, embedding_model, embedding_dim, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid4()),
                        tenant_id,
                        document_id,
                        ch["chunk_index"],
                        ch["content"],
                        vec_val,
                        json.dumps(meta, ensure_ascii=False),
                        ch["page_number"],
                        ch["section_title"],
                        emb.model,
                        emb.dimensions,
                        utc_now(),
                    ),
                )

            conn.execute(
                "UPDATE documents SET status = 'indexed', progress_pct = 100, error_detail = NULL, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (utc_now(), document_id, tenant_id),
            )
        return {"document_id": document_id, "status": "indexed", "page_count": page_count, "chunks_count": len(chunks)}
    except Exception as exc:
        with db_session(tenant_id=tenant_id) as conn:
            conn.execute(
                "UPDATE documents SET status = 'failed', error_detail = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (json.dumps({"error": scrub_secrets(str(exc))}, ensure_ascii=False), utc_now(), document_id, tenant_id),
            )
        raise

"""Chat media routes: voice transcribe/TTS and image attachments under /api/v1/chat.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
and their private helpers unchanged; deps come from the shared modules, not
from main. main.py imports _CHAT_IMAGE_MAX_PER_MESSAGE from here (the message
route enforces the per-message attachment cap).
"""

from __future__ import annotations

from app.envutil import env_int

import os
import threading
from contextlib import contextmanager
from uuid import uuid4

from fastapi import Depends, Request

from app.config import text_only_pilot
from app.db import db_session
from app.deps import ApiError, TenantContext, require_chat_user_scope, require_perm
from app.envelope import ok_response
from app.helpers import require_uuid, utc_now
from contracts import ChatAttachmentUploadRequest, VoiceTranscribeRequest, VoiceTtsRequest

_CHAT_SCOPE = [Depends(require_chat_user_scope("chat"))]


def register_chat_media(app) -> None:
    app.post("/api/v1/chat/transcribe", summary="Transcribe a voice note to text", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_transcribe_voice)
    app.post("/api/v1/chat/tts", summary="Speak text aloud (WAV audio)", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_speak_reply)
    app.post("/api/v1/chat/attachments", status_code=201, summary="Upload an image for a chat message", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_upload_chat_attachment)
    app.get("/api/v1/chat/attachments/{attachment_id}", summary="Download a chat image", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_get_chat_attachment)


def _transcribe_voice(
    request: Request,
    body: VoiceTranscribeRequest,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    if text_only_pilot():
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Voice is disabled in this text-only pilot")

    import base64 as _b64

    from app.services.voice import record_voice_usage, transcribe_voice_note
    from providers.voice import VoiceError, VoiceUnavailable

    try:
        raw = _b64.b64decode(body.audio_base64, validate=True)
    except Exception:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid base64 audio payload")
    with _voice_slot():
        try:
            call = transcribe_voice_note(audio_bytes=raw, mime_type=body.mime_type)
        except VoiceUnavailable as exc:
            raise ApiError(502, "UPSTREAM_UNAVAILABLE", str(exc))
        except VoiceError as exc:
            raise ApiError(400, "VALIDATION_ERROR", str(exc))
    with db_session(tenant_id=ctx.tenant_id) as conn:
        record_voice_usage(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, project_id=None, purpose="voice_transcribe", call=call)
    return ok_response(request, {"text": call.payload, "model": call.model, "latency_ms": call.latency_ms})


_VOICE_SLOTS = threading.BoundedSemaphore(env_int("VOICE_MAX_CONCURRENT", 4))


@contextmanager
def _voice_slot():
    """At most N voice calls in flight; more get a fast 503 instead of exhausting the threadpool."""
    if not _VOICE_SLOTS.acquire(blocking=False):
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Voice is busy, try again in a moment", {"retry_after_seconds": 3})
    try:
        yield
    finally:
        _VOICE_SLOTS.release()


def _speak_reply(
    request: Request,
    body: VoiceTtsRequest,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    if text_only_pilot():
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Voice is disabled in this text-only pilot")

    from fastapi import Response

    from app.services.voice import record_voice_usage, speak_text
    from providers.voice import VoiceError, VoiceUnavailable

    with _voice_slot():
        try:
            call = speak_text(text=body.text, voice=body.voice)
        except VoiceUnavailable as exc:
            raise ApiError(502, "UPSTREAM_UNAVAILABLE", str(exc))
        except VoiceError as exc:
            raise ApiError(400, "VALIDATION_ERROR", str(exc))
    with db_session(tenant_id=ctx.tenant_id) as conn:
        record_voice_usage(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, project_id=None, purpose="voice_tts", call=call)
    return Response(content=call.payload, media_type="audio/wav", headers={"Cache-Control": "no-store"})


_CHAT_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp"}
_CHAT_IMAGE_MAX_BYTES = 4 * 1024 * 1024
_CHAT_IMAGE_MAX_PER_MESSAGE = 4


def _sniff_image_mime(raw: bytes) -> str | None:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def _upload_chat_attachment(
    request: Request,
    body: ChatAttachmentUploadRequest,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    import base64
    import binascii

    mime = body.mime_type.strip().lower()
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in _CHAT_IMAGE_MIMES:
        raise ApiError(400, "VALIDATION_ERROR", "Only PNG, JPEG or WebP images are supported")
    if len(body.data_base64) > _CHAT_IMAGE_MAX_BYTES * 4 // 3 + 16:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Image is larger than 4 MB")
    try:
        raw = base64.b64decode(body.data_base64, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "VALIDATION_ERROR", "Image data is not valid base64")
    if not raw or len(raw) > _CHAT_IMAGE_MAX_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Image is larger than 4 MB")
    sniffed = _sniff_image_mime(raw)
    if sniffed is None:
        raise ApiError(400, "VALIDATION_ERROR", "File content is not a PNG, JPEG or WebP image")
    attachment_id = str(uuid4())
    filename = (body.filename.strip().replace("\\", "/").split("/")[-1] or "image")[:255]
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conn.execute(
            "INSERT INTO chat_attachments (id, tenant_id, user_id, filename, mime_type, size_bytes, data_base64, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (attachment_id, ctx.tenant_id, ctx.user_id, filename, sniffed, len(raw), base64.b64encode(raw).decode("ascii"), utc_now()),
        )
    return ok_response(
        request,
        {"attachment_id": attachment_id, "type": "image", "mime_type": sniffed, "filename": filename, "size": len(raw)},
        status_code=201,
    )


def _get_chat_attachment(
    request: Request,
    attachment_id: str,
    ctx: TenantContext = Depends(require_perm("conversation:read")),
):
    import base64

    from fastapi import Response

    attachment_id = require_uuid(attachment_id, "attachment_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute(
            "SELECT mime_type, data_base64 FROM chat_attachments WHERE id = ? AND tenant_id = ?",
            (attachment_id, ctx.tenant_id),
        ).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Attachment not found")
    return Response(
        content=base64.b64decode(row["data_base64"]),
        media_type=row["mime_type"],
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )



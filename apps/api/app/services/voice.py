"""Voice notes and spoken replies for chat: transcribe uploaded audio and synthesize replies.

Thin wrapper over packages/providers/providers/voice.py that records model usage with
purpose labels (voice_transcribe / voice_tts) so /usage shows the split.
"""

from __future__ import annotations

import os
from typing import Any

from providers.voice import VoiceCall, VoiceError, synthesize_speech, transcribe_audio


def _gemini_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise VoiceError("GEMINI_API_KEY is not configured")
    return key


def transcribe_voice_note(*, audio_bytes: bytes, mime_type: str) -> VoiceCall:
    return transcribe_audio(api_key=_gemini_key(), audio_bytes=audio_bytes, mime_type=mime_type)


def speak_text(*, text: str, voice: str | None = None) -> VoiceCall:
    return synthesize_speech(api_key=_gemini_key(), text=text, voice=voice)


def record_voice_usage(
    conn: Any,
    *,
    tenant_id: str,
    user_id: str | None,
    project_id: str | None,
    purpose: str,
    call: VoiceCall,
) -> None:
    """Best-effort usage row; never breaks the request."""
    try:
        from app.services.budget import record_actual_usage

        record_actual_usage(
            conn,
            tenant_id=tenant_id,
            user_id=user_id,
            project_id=project_id,
            task_id=None,
            agent_key=f"purpose:{purpose}",
            provider="gemini",
            model=call.model,
            tokens_in=call.tokens_in,
            tokens_out=call.tokens_out,
            cost_usd=0.0,  # both voice calls ride the Gemini free tier
            is_actual=not call.tokens_estimated,
        )
    except Exception as exc:  # noqa: BLE001 - best effort, but a silent gap in usage numbers must leave a trace
        from app.observability import log_event

        log_event("voice.usage_record_failed", tenant_id=tenant_id, error_type=type(exc).__name__)

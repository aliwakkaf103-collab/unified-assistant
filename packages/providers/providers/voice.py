"""Gemini voice adapters: audio transcription (generateContent with inline audio) and TTS (Interactions API).

Both use the same Gemini API key and free-tier models:
- Transcription: gemini-3.5-flash-lite accepts audio input directly.
- Speech: gemini-3.8-flash-lite-tts via the Interactions API (v1beta), unary calls return
  a complete WAV; if a raw PCM stream comes back instead it is wrapped in a WAV header.
"""

from __future__ import annotations

import base64
import os
import struct
import time
from dataclasses import dataclass
from typing import Any


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_TRANSCRIBE_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TTS_MODEL = "gemini-3.8-flash-lite-tts"
DEFAULT_TTS_VOICE = "Kore"

TRANSCRIBE_PROMPT = (
    "Transcribe this audio verbatim in its original language (most likely Levantine/Syrian Arabic). "
    "Return only the transcript text: no labels, no translation, no timestamps."
)

ALLOWED_AUDIO_MIME: dict[str, str] = {
    "audio/webm": "webm",
    "audio/webm;codecs=opus": "webm",
    "audio/ogg": "ogg",
    "audio/ogg;codecs=opus": "ogg",
    "audio/mp4": "mp4",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/flac": "flac",
}

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # ~5 minutes of opus; keeps base64 bodies sane
MAX_TTS_CHARS = 4000


class VoiceError(Exception):
    """Raised for invalid voice input or provider failures."""


@dataclass(frozen=True)
class VoiceCall:
    payload: bytes | str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    tokens_estimated: bool


def _wav_header(pcm_bytes: int, *, sample_rate: int = 24000, channels: int = 1, bits: int = 16) -> bytes:
    """RIFF/WAVE header for 16-bit little-endian PCM."""
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + pcm_bytes,
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits,
        b"data",
        pcm_bytes,
    )


def ensure_wav(raw: bytes) -> bytes:
    """Unary TTS returns WAV with a RIFF header; wrap raw L16 24 kHz mono PCM if not."""
    if raw[:4] == b"RIFF":
        return raw
    return _wav_header(len(raw)) + raw


class VoiceUnavailable(VoiceError):
    """The voice provider timed out or failed; callers map this to 502, not a hang."""


def _post_with_retry(url, *, headers, json_body, timeout_seconds, max_retries=1):
    """Hard-bounded provider call. No long Retry-After sleeps: one quick retry at most, then VoiceUnavailable."""
    import httpx

    deadline = time.monotonic() + max(timeout_seconds, 1.0) * 1.5
    last = "unknown"
    for attempt in range(max_retries + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            with httpx.Client(timeout=min(timeout_seconds, remaining)) as client:
                resp = client.post(url, headers=headers, json=json_body)
            if resp.status_code < 400:
                return resp.json()
            last = f"HTTP {resp.status_code}"
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                try:
                    delay = float(resp.headers.get("Retry-After", "1"))
                except ValueError:
                    delay = 1.0
                if delay <= 3.0 and time.monotonic() + delay < deadline:
                    time.sleep(max(delay, 0.5))
                    continue
            break
        except httpx.HTTPError as exc:
            last = type(exc).__name__
            if attempt >= max_retries:
                break
    raise VoiceUnavailable(f"voice provider unavailable ({last})")


def transcribe_audio(
    *,
    api_key: str,
    audio_bytes: bytes,
    mime_type: str,
    model: str | None = None,
    timeout_seconds: float = float(os.getenv("VOICE_TIMEOUT_SECONDS", "20")),
) -> VoiceCall:
    """Transcribe a voice note with the chat model (audio input is free tier)."""
    if not api_key:
        raise VoiceError("GEMINI_API_KEY is required")
    if not audio_bytes:
        raise VoiceError("empty audio")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise VoiceError(f"audio too large ({len(audio_bytes)} bytes > {MAX_AUDIO_BYTES})")
    # Browsers differ on "audio/webm;codecs=opus" vs "audio/webm; codecs=opus": ignore whitespace.
    mime = "".join(mime_type.split()).lower()
    if mime not in ALLOWED_AUDIO_MIME:
        raise VoiceError(f"unsupported audio type: {mime_type}")
    model = model or os.getenv("VOICE_TRANSCRIBE_MODEL", DEFAULT_TRANSCRIBE_MODEL)
    t0 = time.monotonic()
    body: dict[str, Any] = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio_bytes).decode("ascii")}},
                    {"text": TRANSCRIBE_PROMPT},
                ],
            }
        ]
    }
    data = _post_with_retry(
        f"{GEMINI_BASE_URL}/models/{model}:generateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json_body=body,
        timeout_seconds=timeout_seconds,
        max_retries=1,
    )
    cand = (data.get("candidates") or [{}])[0]
    parts = cand.get("content", {}).get("parts", [])
    text = " ".join(str(p.get("text", "")).strip() for p in parts if "text" in p).strip()
    usage = data.get("usageMetadata", {}) or {}
    return VoiceCall(
        payload=text,
        model=model,
        tokens_in=int(usage.get("promptTokenCount", 0) or 0),
        tokens_out=int(usage.get("candidatesTokenCount", 0) or 0),
        latency_ms=int((time.monotonic() - t0) * 1000),
        tokens_estimated=False,
    )


def _extract_audio(data: Any) -> bytes:
    """Pull base64 audio out of an Interactions API response (steps[].content[].data)."""
    chunks: list[bytes] = []
    if isinstance(data, dict):
        for step in data.get("steps") or []:
            if not isinstance(step, dict):
                continue
            for item in step.get("content") or []:
                if isinstance(item, dict) and item.get("data"):
                    try:
                        chunks.append(base64.b64decode(str(item["data"])))
                    except Exception:
                        continue
        # Some shapes put outputs at the top level.
        for item in data.get("outputs") or []:
            if isinstance(item, dict) and item.get("data"):
                try:
                    chunks.append(base64.b64decode(str(item["data"])))
                except Exception:
                    continue
    if not chunks:
        raise VoiceError("TTS response carried no audio data")
    return b"".join(chunks)


def synthesize_speech(
    *,
    api_key: str,
    text: str,
    model: str | None = None,
    voice: str | None = None,
    style: str | None = None,
    timeout_seconds: float = float(os.getenv("VOICE_TIMEOUT_SECONDS", "20")),
) -> VoiceCall:
    """Text-to-speech via the Gemini Interactions API. Returns WAV bytes."""
    if not api_key:
        raise VoiceError("GEMINI_API_KEY is required")
    text = text.strip()
    if not text:
        raise VoiceError("empty text")
    if len(text) > MAX_TTS_CHARS:
        raise VoiceError(f"text too long ({len(text)} chars > {MAX_TTS_CHARS})")
    model = model or os.getenv("TTS_MODEL", DEFAULT_TTS_MODEL)
    voice = voice or os.getenv("TTS_VOICE", DEFAULT_TTS_VOICE)
    t0 = time.monotonic()
    annotations = [{"type": "speech_metadata", **({"style": style} if style else {})}]
    body: dict[str, Any] = {
        "model": model,
        "input": [{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": annotations}]}],
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    data = _post_with_retry(
        f"{GEMINI_BASE_URL}/interactions",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json_body=body,
        timeout_seconds=timeout_seconds,
        max_retries=1,
    )
    wav = ensure_wav(_extract_audio(data))
    # Interactions usage shape is not documented; estimate honestly (25 audio tokens/sec, PCM 48k bytes/sec).
    est_in = max(1, len(text) // 4)
    est_out = max(1, len(wav) * 25 // 48000)
    return VoiceCall(
        payload=wav,
        model=model,
        tokens_in=est_in,
        tokens_out=est_out,
        latency_ms=int((time.monotonic() - t0) * 1000),
        tokens_estimated=True,
    )

# Voice service — `app/services/voice.py`

Developer page for `apps/api/app/services/voice.py` at base commit `35575ad`.
Thin wrapper over the Gemini voice provider in `packages/providers/providers/voice.py`:
it transcribes voice notes, synthesizes spoken replies, and records each call as a
usage row with a purpose label (`voice_transcribe` / `voice_tts`) so `/usage` shows
the split. It holds no state and stores no audio.

## What it does

- `transcribe_voice_note()` sends uploaded audio to Gemini for transcription and
  returns the transcript text (`VoiceCall.payload`), the model used, token counts,
  and latency.
- `speak_text()` sends text to Gemini TTS and returns WAV audio bytes
  (`VoiceCall.payload`), the model used, estimated token counts, and latency.
- `record_voice_usage()` writes one usage row per call (see Reads and writes).
  It is best-effort: any failure is swallowed (`except Exception: pass`) so a
  usage-write failure never breaks the chat request.

All provider behaviour — models, MIME allowlist, size caps, retries, WAV wrapping —
lives in `providers.voice`, not here. This module only supplies the API key
(`_gemini_key()`) and forwards the arguments.

## Entry points

All three functions are in `apps/api/app/services/voice.py`.

- `_gemini_key() -> str` — reads `GEMINI_API_KEY` from the environment, strips it,
  and raises `VoiceError("GEMINI_API_KEY is not configured")` when it is empty or
  missing.
- `transcribe_voice_note(*, audio_bytes: bytes, mime_type: str) -> VoiceCall` —
  calls `providers.voice.transcribe_audio(api_key=<redacted>(), audio_bytes=...,
  mime_type=...)`. It passes no model or timeout, so the provider defaults apply
  (see Provider defaults below).
- `speak_text(*, text: str, voice: str | None = None) -> VoiceCall` — calls
  `providers.voice.synthesize_speech(api_key=<redacted>(), text=..., voice=...)`.
  `voice=None` means the provider default voice.
- `record_voice_usage(conn, *, tenant_id, user_id, project_id, purpose, call) -> None`
  — lazily imports `record_actual_usage` from `app.services.budget` and calls it
  with `task_id=None`, `agent_key=f"purpose:{purpose}"`, `provider="gemini"`,
  `model=call.model`, `tokens_in=call.tokens_in`, `tokens_out=call.tokens_out`,
  `cost_usd=0.0` (comment in source: both voice calls ride the Gemini free tier),
  and `is_actual=not call.tokens_estimated`.

## Callers

Only two callers, both route handlers in `apps/api/app/main.py`. Each imports the
service functions locally inside the handler.

- `transcribe_voice()` — `POST /api/v1/chat/transcribe`. Requires the `chat` user
  scope and `conversation:write` permission. Base64-decodes `body.audio_base64`
  (400 `VALIDATION_ERROR` on bad base64), runs `transcribe_voice_note()` inside
  `_voice_slot()`, maps `VoiceUnavailable` to 502 `UPSTREAM_UNAVAILABLE` and
  `VoiceError` to 400 `VALIDATION_ERROR`, then calls `record_voice_usage()` with
  `purpose="voice_transcribe"` inside a `db_session` and returns
  `{text, model, latency_ms}`. Both endpoints are also in `openapi.yaml`
  (`/api/v1/chat/transcribe`, operationId `transcribe_voice_api_v1_chat_transcribe_post`).
- `speak_reply()` — `POST /api/v1/chat/tts`. Same scope, permission, slot, and
  error mapping. Runs `speak_text(text=body.text, voice=body.voice)`, records usage
  with `purpose="voice_tts"`, and returns the WAV bytes as `audio/wav` with
  `Cache-Control: no-store`. In `openapi.yaml` as `/api/v1/chat/tts`
  (operationId `speak_reply_api_v1_chat_tts_post`).

Concurrency: `_voice_slot()` in `main.py` is a `threading.BoundedSemaphore` sized
from `VOICE_MAX_CONCURRENT` (default `4`). A call arriving when all slots are held
gets a fast 503 `SERVICE_UNAVAILABLE` with `retry_after_seconds: 3` instead of
queueing. The two routes are the only holders of a slot.

## Reads and writes

Reads:

- Environment: `GEMINI_API_KEY` via `_gemini_key()` (required for both calls).
  `VOICE_MAX_CONCURRENT` is read by `main.py`, not by this module.
- Request input only: audio bytes plus MIME type (`transcribe_voice_note`), text
  plus optional voice name (`speak_text`). No file, database, or cache reads in
  this module.

Writes:

- `record_voice_usage()` writes one row to `usage_records` via
  `app.services.budget.record_actual_usage()` (see `budget.py`:
  `record_actual_usage()` inserts the row and also writes an audit event
  `usage.recorded` and increments `usage.tokens_in` / `usage.tokens_out`
  metrics). The row carries `agent_key="purpose:voice_transcribe"` or
  `"purpose:voice_tts"`, `provider="gemini"`, `cost_usd=0.0`, and
  `is_actual=True` for transcription (real token counts from
  `usageMetadata`) but `is_actual=False` for TTS (token counts are estimates).
- No other writes. Audio is not stored; the transcript and WAV bytes are returned
  to the caller and not persisted by this module.

## Provider defaults (`providers/voice.py`)

These are the defaults this module inherits by not passing `model` or
`timeout_seconds`:

- Transcription: `transcribe_audio()` posts inline base64 audio plus
  `TRANSCRIBE_PROMPT` (verbatim transcription, original language, most likely
  Levantine/Syrian Arabic; no labels, translation, or timestamps) to
  `POST {GEMINI_BASE_URL}/models/{model}:generateContent`, default model
  `gemini-3.5-flash-lite` (`DEFAULT_TRANSCRIBE_MODEL`, overridable with
  `VOICE_TRANSCRIBE_MODEL`). Rejects empty audio, audio over `MAX_AUDIO_BYTES`
  (10 MiB), and MIME types outside `ALLOWED_AUDIO_MIME` (webm, ogg, mp4, mp3,
  wav, m4a, aac, flac, with `;codecs=opus` variants; surrounding whitespace in
  the MIME type is stripped before the check). Token counts come from the
  response `usageMetadata`, `tokens_estimated=False`.
- TTS: `synthesize_speech()` posts to `POST {GEMINI_BASE_URL}/interactions`,
  default model `gemini-3.8-flash-lite-tts` (`DEFAULT_TTS_MODEL`, overridable
  with `TTS_MODEL`), default voice `Kore` (`DEFAULT_TTS_VOICE`, overridable with
  `TTS_VOICE`). Rejects empty text and text over `MAX_TTS_CHARS` (4000).
  `_extract_audio()` pulls base64 audio from `steps[].content[].data` (or top-level
  `outputs`) and raises `VoiceError` when the response carries no audio;
  `ensure_wav()` passes through audio that already has a RIFF header and wraps
  raw 24 kHz mono 16-bit PCM in a WAV header otherwise. Token counts are
  estimates (25 audio tokens/sec), `tokens_estimated=True`.
- Both: `_post_with_retry()` allows at most one quick retry, only for HTTP
  429/500/502/503/504 with a `Retry-After` of 3 s or less, and raises
  `VoiceUnavailable` (a `VoiceError` subclass, mapped to 502 by the routes) on
  timeout or failure. Default timeout is `VOICE_TIMEOUT_SECONDS` (default `20`).
- `VoiceCall` is a frozen dataclass: `payload` (text or WAV bytes), `model`,
  `tokens_in`, `tokens_out`, `latency_ms`, `tokens_estimated`.

## Request contracts (`packages/contracts/contracts/__init__.py`)

- `VoiceTranscribeRequest`: `mime_type` (1–128 chars), `audio_base64` (1–32,000,000
  chars — a pre-decode cap of roughly 24 MB of raw audio).
- `VoiceTtsRequest`: `text` (1–4000 chars), `voice` optional (max 64 chars).

## Tests that cover it

Tests were read, not run. No test file imports `app.services.voice` directly;
coverage of this module is indirect, through the provider it wraps and the routes
that call it.

- `tests/unit/test_voice.py` — provider-level, mocked `_post_with_retry`:
  `test_transcribe_sends_inline_audio_and_reads_text`,
  `test_transcribe_rejects_bad_mime_and_oversize`, `test_ensure_wav_passthrough_and_wrap`,
  `test_tts_builds_interactions_body_and_returns_wav`, `test_tts_wraps_raw_pcm`,
  `test_tts_errors_without_audio`, `test_tts_rejects_empty_and_long_text`,
  `test_contract_models` (constructs `VoiceTranscribeRequest` / `VoiceTtsRequest`).
- `tests/unit/test_voice_audio_cap.py` — `TestVoiceAudioCap`: oversized
  `audio_base64` (32,000,001 chars) is rejected by `VoiceTranscribeRequest`
  validation; a normal voice note is accepted.
- `tests/unit/test_voice_mime_whitespace.py` — `TestVoiceMimeWhitespace`:
  `audio/webm; codecs=opus` (space after the semicolon) is accepted and
  normalised to `audio/webm;codecs=opus` before sending; `video/mp4` is still
  rejected.
- `tests/unit/test_voice_timeout_m1.py` — `VoiceTimeoutTest`: provider timeout
  becomes `VoiceUnavailable` (bounded, never a hang); a 60 s `Retry-After` is not
  slept; a connect error on transcribe becomes `VoiceUnavailable`.
- `tests/unit/test_voice_health_isolation_m1.py` — `VoiceHealthIsolationTest`:
  source-level checks that `/readyz` is async on a dedicated executor and that
  exactly two `with _voice_slot():` blocks exist in `main.py`, plus a live check
  that a full semaphore makes `_voice_slot()` raise a 503.
- `tests/unit/test_web_chat_voice.py`, `tests/unit/test_web_voice_cancel.py`,
  `tests/unit/test_web_voice_press.py`, `tests/unit/test_web_voice_timer.py` —
  web-UI tests for the chat voice controls; they exercise the browser side, not
  this service module.
- Not covered by any test found: `record_voice_usage()` itself (no test calls it
  or asserts a `usage_records` row with a `purpose:voice_*` key) and
  `_gemini_key()` (no test for the missing-key `VoiceError`).

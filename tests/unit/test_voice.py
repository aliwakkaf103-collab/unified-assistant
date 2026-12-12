"""Voice backend: Gemini transcription + TTS provider adapters (mocked HTTP)."""

from __future__ import annotations

import base64

import pytest

from providers.voice import (
    MAX_AUDIO_BYTES,
    VoiceError,
    ensure_wav,
    synthesize_speech,
    transcribe_audio,
)


def _fake_post_factory(payload):
    calls = []

    def fake(url, *, headers, json_body, timeout_seconds, **kw):
        calls.append({"url": url, "body": json_body, "headers": headers})
        return payload

    return fake, calls


def test_transcribe_sends_inline_audio_and_reads_text(monkeypatch):
    payload = {
        "candidates": [{"content": {"parts": [{"text": "شو الأخبار"}]}}],
        "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 6},
    }
    fake, calls = _fake_post_factory(payload)
    monkeypatch.setattr("providers.voice._post_with_retry", fake)
    res = transcribe_audio(api_key="k", audio_bytes=b"fake-opus", mime_type="audio/webm;codecs=opus")
    assert res.payload == "شو الأخبار"
    assert res.tokens_in == 120 and res.tokens_out == 6
    assert res.model == "gemini-3.5-flash-lite"
    (call,) = calls
    assert call["url"].endswith("/models/gemini-3.5-flash-lite:generateContent")
    part = call["body"]["contents"][0]["parts"][0]["inline_data"]
    assert part["mime_type"] == "audio/webm;codecs=opus"
    assert base64.b64decode(part["data"]) == b"fake-opus"


def test_transcribe_rejects_bad_mime_and_oversize():
    with pytest.raises(VoiceError):
        transcribe_audio(api_key="k", audio_bytes=b"x", mime_type="video/mp4")
    with pytest.raises(VoiceError):
        transcribe_audio(api_key="k", audio_bytes=b"x" * (MAX_AUDIO_BYTES + 1), mime_type="audio/ogg")


def test_ensure_wav_passthrough_and_wrap():
    riff = b"RIFF" + b"\x00" * 60
    assert ensure_wav(riff) is riff
    pcm = b"\x01\x02" * 2400
    out = ensure_wav(pcm)
    assert out[:4] == b"RIFF" and out[8:12] == b"WAVE"
    assert len(out) == 44 + len(pcm)


def test_tts_builds_interactions_body_and_returns_wav(monkeypatch):
    wav = b"RIFF" + b"\x00" * 100
    payload = {"steps": [{"content": [{"type": "audio", "data": base64.b64encode(wav).decode()}]}]}
    fake, calls = _fake_post_factory(payload)
    monkeypatch.setattr("providers.voice._post_with_retry", fake)
    res = synthesize_speech(api_key="k", text="أهلين علي", voice="Kore")
    assert res.payload == wav
    assert res.model == "gemini-3.8-flash-lite-tts"
    assert res.tokens_estimated is True
    (call,) = calls
    assert call["url"].endswith("/interactions")
    assert call["body"]["model"] == "gemini-3.8-flash-lite-tts"
    assert call["body"]["generation_config"]["speech_config"] == [{"voice": "Kore"}]
    content = call["body"]["input"][0]["content"][0]
    assert content["type"] == "text" and content["text"] == "أهلين علي"


def test_tts_wraps_raw_pcm(monkeypatch):
    pcm = b"\x05\x00" * 4800
    payload = {"steps": [{"content": [{"data": base64.b64encode(pcm).decode()}]}]}
    fake, _ = _fake_post_factory(payload)
    monkeypatch.setattr("providers.voice._post_with_retry", fake)
    res = synthesize_speech(api_key="k", text="hello")
    assert res.payload[:4] == b"RIFF"
    assert res.payload[44:] == pcm


def test_tts_errors_without_audio(monkeypatch):
    fake, _ = _fake_post_factory({"steps": []})
    monkeypatch.setattr("providers.voice._post_with_retry", fake)
    with pytest.raises(VoiceError):
        synthesize_speech(api_key="k", text="hello")


def test_tts_rejects_empty_and_long_text():
    with pytest.raises(VoiceError):
        synthesize_speech(api_key="k", text="   ")
    with pytest.raises(VoiceError):
        synthesize_speech(api_key="k", text="x" * 4001)


def test_contract_models():
    from contracts import VoiceTranscribeRequest, VoiceTtsRequest

    VoiceTranscribeRequest(mime_type="audio/webm", audio_base64="QUJD")
    VoiceTtsRequest(text="مرحبا")
    with pytest.raises(Exception):
        VoiceTtsRequest(text="")

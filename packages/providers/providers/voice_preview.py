"""Offline preview for proposed voice provider requests; no credentials or egress."""
from __future__ import annotations

import hashlib
import io
import wave


MAX_AUDIO_BYTES = 2 * 1024 * 1024


def transcribe_preview(audio: bytes) -> dict:
    if type(audio) is not bytes or not 44 <= len(audio) <= MAX_AUDIO_BYTES:
        raise ValueError('Expected a short WAV recording')
    try:
        with wave.open(io.BytesIO(audio), 'rb') as stream:
            rate = stream.getframerate()
            sample_width, channels, frames = stream.getsampwidth(), stream.getnchannels(), stream.getnframes()
            if rate not in {8000, 16000, 22050, 24000, 32000, 44100, 48000} or channels not in {1, 2} or sample_width != 2:
                raise ValueError('Expected 16-bit PCM audio')
            if not 0 < frames <= rate * 30 or len(stream.readframes(frames)) != frames * channels * sample_width:
                raise ValueError('Invalid or overlong audio')
    except (wave.Error, EOFError):
        raise ValueError('Invalid WAV recording') from None
    return {'tool': 'voice.transcribe', 'provider_candidate': 'Groq Whisper', 'language': 'ar',
            'sha256': hashlib.sha256(audio).hexdigest(), 'duration_ms': round(frames * 1000 / rate),
            'requires_user_authorization_for_egress': True, 'external_call_made': False}


def synthesize_preview(text: str) -> dict:
    if not isinstance(text, str) or not text.strip() or len(text) > 450 or any(not (c.isprintable() or c == '\n') for c in text):
        raise ValueError('Expected 1 to 450 characters of speech text')
    return {'tool': 'voice.synthesize', 'voice_candidate': 'ar-SY-AmanyNeural', 'chars': len(text),
            'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
            'requires_user_authorization_for_egress': True, 'external_call_made': False}

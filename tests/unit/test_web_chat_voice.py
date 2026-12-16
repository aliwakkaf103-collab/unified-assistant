"""Multimodal A: chat voice UI structure tests (mic + transcribe, TTS replies)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_voice_api_uses_verified_endpoint_contracts():
    api = (WEB / "voice" / "voiceApi.ts").read_text()
    # Contracts live-verified by the lead on the deployed API (Dec 3).
    assert '"/chat/transcribe"' in api
    assert "audio_base64" in api and "mime_type" in api
    assert '"/chat/tts"' in api
    assert "apiFetchBlob" in api  # TTS returns audio/wav, not JSON
    assert "MAX_TTS_TEXT = 4000" in api  # server-side cap mirrored client-side


def test_recorder_reviews_text_before_sending():
    recorder = (WEB / "voice" / "VoiceRecorderButton.tsx").read_text()
    assert "MediaRecorder" in recorder
    assert "getUserMedia" in recorder
    # Text goes to the composer for review; the recorder never sends directly.
    assert "onText(text)" in recorder
    assert '"/conversations' not in recorder
    assert "voiceInputSupported" in recorder  # graceful no-render when unsupported


def test_tts_button_caches_audio_and_supports_autoplay():
    player = (WEB / "voice" / "TtsPlayButton.tsx").read_text()
    assert "synthesizeSpeech" in player
    assert "autoplay" in player
    assert "URL.revokeObjectURL" in player


def test_chat_screen_wires_mic_and_reply_audio():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "VoiceRecorderButton" in screen
    assert "TtsPlayButton" in screen
    # Autoplay only follows a voice-originated send.
    assert "voiceDraftRef" in screen
    assert "voiceAutoplayId" in screen


def test_blob_client_mirrors_auth_and_never_json_parses_binary():
    client = (WEB / "api" / "client.ts").read_text()
    assert "export async function apiFetchBlob" in client
    blob = client.split("export async function apiFetchBlob", 1)[1]
    # Cookie-only session: credentials travel with the request, no Bearer header.
    assert 'credentials: "include"' in blob and "X-CSRF-Token" in blob
    assert "Authorization" not in blob
    assert "res.blob()" in blob


def test_translations_cover_voice_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("voiceRecord", "voiceStop", "voiceTranscribing", "voicePlay", "voicePause", "voiceRetry"):
        assert translations.count(f"{key}:") == 2, key

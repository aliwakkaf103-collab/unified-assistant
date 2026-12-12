"""Voice recording can be canceled without transcribing.

Found 2026-12-03: once a recording started, the only way out was stop, which
transcribed whatever was captured and inserted it into the composer - a pocket
tap or a changed mind meant waiting for transcription and clearing the draft by
hand. Escape or the inline x now discards the clip: no transcribe call, no
composer change.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/voice/VoiceRecorderButton.tsx").read_text(encoding="utf-8")
TRANSLATIONS = (ROOT / "apps/web/src/i18n/translations.ts").read_text(encoding="utf-8")


def test_cancel_discards_the_clip_before_transcription() -> None:
    assert "cancelRequestedRef" in TSX
    onstop = TSX[TSX.index("recorder.onstop"):]
    # The cancel check runs before any transcribeAudio call inside onstop.
    assert onstop.index("cancelRequestedRef.current") < onstop.index("transcribeAudio")


def test_escape_cancels_while_recording() -> None:
    assert 'document.addEventListener("keydown", onKey)' in TSX
    assert 'e.key !== "Escape"' in TSX
    # preventDefault marks the key handled so a screen-level back-out skips it.
    assert "e.preventDefault();" in TSX


def test_cancel_button_only_appears_while_recording() -> None:
    assert '{phase === "recording" && (' in TSX
    assert 'className="voice-mic-cancel icon-btn"' in TSX
    assert 'aria-label={t("voiceCancel")}' in TSX


def test_voice_cancel_copy_exists_in_both_languages() -> None:
    assert TRANSLATIONS.count("voiceCancel:") == 2

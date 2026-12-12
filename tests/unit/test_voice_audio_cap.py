"""VoiceTranscribeRequest.audio_base64 had no cap: any size body was decoded and
sent to the voice provider. Now capped pre-decode, like chat images/documents."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import VoiceTranscribeRequest  # noqa: E402


class TestVoiceAudioCap(unittest.TestCase):
    def test_oversized_audio_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            VoiceTranscribeRequest(mime_type="audio/ogg", audio_base64="A" * 32_000_001)

    def test_normal_voice_note_accepted(self) -> None:
        req = VoiceTranscribeRequest(mime_type="audio/ogg", audio_base64="T2dTdA==")
        self.assertEqual(req.mime_type, "audio/ogg")


if __name__ == "__main__":
    unittest.main()

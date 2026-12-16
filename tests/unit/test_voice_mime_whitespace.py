from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers import voice  # noqa: E402


class TestVoiceMimeWhitespace(unittest.TestCase):
    def _call(self, mime):
        data = {"candidates": [{"content": {"parts": [{"text": "marhaba"}]}}]}
        with patch.object(voice, "_post_with_retry", return_value=data) as m:
            out = voice.transcribe_audio(api_key="k", audio_bytes=b"abc", mime_type=mime)
        return out, m

    def test_space_after_semicolon_is_accepted(self):
        out, m = self._call("audio/webm; codecs=opus")
        self.assertEqual(out.payload, "marhaba")
        sent = m.call_args.kwargs["json_body"]["contents"][0]["parts"][0]["inline_data"]["mime_type"]
        self.assertEqual(sent, "audio/webm;codecs=opus")

    def test_unsupported_type_still_rejected(self):
        with self.assertRaises(voice.VoiceError):
            self._call("video/mp4")


if __name__ == "__main__":
    unittest.main()

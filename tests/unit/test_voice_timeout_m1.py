import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("packages/providers", "packages/domain", "packages/policies"):
    sys.path.insert(0, str(ROOT / pkg))

import httpx  # noqa: E402
from providers import voice  # noqa: E402


class VoiceTimeoutTest(unittest.TestCase):
    def test_provider_timeout_becomes_bounded_voice_unavailable(self):
        self.assertLessEqual(voice.synthesize_speech.__kwdefaults__["timeout_seconds"], 30)
        with mock.patch.object(httpx.Client, "post", side_effect=httpx.ReadTimeout("slow")):
            with self.assertRaises(voice.VoiceUnavailable):
                voice.synthesize_speech(api_key="k", text="hello")

    def test_long_retry_after_is_not_slept(self):
        resp = httpx.Response(429, headers={"Retry-After": "60"}, request=httpx.Request("POST", "http://x"))
        with mock.patch.object(httpx.Client, "post", return_value=resp), mock.patch.object(voice.time, "sleep") as sl:
            with self.assertRaises(voice.VoiceUnavailable) as cm:
                voice.synthesize_speech(api_key="k", text="hello")
        sl.assert_not_called()
        self.assertIn("429", str(cm.exception))

    def test_transcribe_failure_is_voice_unavailable(self):
        with mock.patch.object(httpx.Client, "post", side_effect=httpx.ConnectError("boom")):
            with self.assertRaises(voice.VoiceUnavailable):
                voice.transcribe_audio(api_key="k", audio_bytes=b"abc", mime_type="audio/webm")


if __name__ == "__main__":
    unittest.main()

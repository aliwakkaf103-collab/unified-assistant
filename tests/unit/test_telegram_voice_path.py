"""Telegram voice reply path: ask/voice-in rules, TTS stub, exact items as text. Synthetic."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/voice"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app import telegram_channel as tg  # noqa: E402


class TestVoicePath(unittest.TestCase):
    def _run(self, request_text: str, reply: str, *, user_sent_voice: bool = False, synth_ok: bool = True):
        sent_voice: list[bytes] = []
        sent_text: list[str] = []
        synth_calls: list[str] = []

        def synth(text: str):
            synth_calls.append(text)
            return b"OGGFALS" if synth_ok else None

        with (
            mock.patch.object(tg, "send_telegram_voice", lambda cid, b: sent_voice.append(b) or True),
            mock.patch.object(tg, "send_telegram_message", lambda cid, t: sent_text.append(t)),
        ):
            out = tg._maybe_send_voice("7", request_text, reply, user_sent_voice=user_sent_voice, synthesize=synth)
        return out, sent_voice, sent_text, synth_calls

    def test_explicit_ask_gets_voice_and_text(self) -> None:
        out, voice, text, calls = self._run("بصوتك كيف الطقس؟", "الطقس اليوم صافي ومنيح، العظمى 21.")
        self.assertTrue(out)
        self.assertEqual(len(voice), 1)
        self.assertEqual(len(calls), 1)

    def test_no_intent_no_voice(self) -> None:
        out, voice, _text, calls = self._run("شو الطقس؟", "الطقس صافي.")
        self.assertFalse(out)
        self.assertEqual(voice, [])
        self.assertEqual(calls, [])

    def test_voice_in_short_answer_gets_voice(self) -> None:
        out, voice, _t, _c = self._run("كيفك؟", "تمام والحمد لله.", user_sent_voice=True)
        self.assertTrue(out)
        self.assertEqual(len(voice), 1)

    def test_long_or_linked_answer_stays_text(self) -> None:
        out, voice, _t, calls = self._run("بصوتك احكيلي", "x" * 600)
        self.assertFalse(out)
        self.assertEqual(voice, [])
        out2, voice2, _t2, _c2 = self._run("بصوتك احكيلي", "شوف https://example.com/x")
        self.assertFalse(out2)
        self.assertEqual(voice2, [])

    def test_exact_items_ride_as_text(self) -> None:
        reply = "رقم التتبع 123456789 جاهز."
        out, voice, text, _c = self._run("بصوتك شو الرقم؟", reply)
        self.assertTrue(out)
        self.assertTrue(any("123456789" in t for t in text), "exact items must be copyable text")

    def test_tts_failure_leaves_text_only(self) -> None:
        out, voice, _t, _c = self._run("بصوتك كيفك", "تمام.", synth_ok=False)
        self.assertFalse(out)
        self.assertEqual(voice, [])


if __name__ == "__main__":
    unittest.main()

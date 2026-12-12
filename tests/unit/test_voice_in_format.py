"""Voice input (STT) and outbound format handling tests.

Voice-in goes through telegram_channel.process_update directly (same harness
as the cross-channel slice): a linked Telegram chat sends a voice note, the
download + transcribe steps are stubbed, and the transcript is answered like a
typed message with the voice-reply flag set. Format handling is proven with a
real ffmpeg wav -> OGG/Opus conversion.
"""
from __future__ import annotations

import asyncio
import itertools
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/voice"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from starlette.requests import Request  # noqa: E402

import app.conversations_api as conv_api  # noqa: E402
from app import telegram_channel as tg  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from app.security import hash_token  # noqa: E402

NOW = "2026-12-12T00:00:00Z"
CHAT_ID = 4243


def _req() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "query_string": b""})


def _voice_update(uid: int, file_id: str = "vid-1") -> dict:
    return {"update_id": uid, "message": {"chat": {"id": CHAT_ID, "type": "private"},
                                          "voice": {"file_id": file_id, "mime_type": "audio/ogg", "duration": 2}}}


class TestVoiceIn(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "voice-slice"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Voice",
                "tenant_name": "Voice WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        with db_session() as c:
            row = c.execute("SELECT id FROM users WHERE email = ?", (f"{slug}@example.test",)).fetchone()
            cls.user_id = str(row["id"])
            trow = c.execute("SELECT id FROM tenants WHERE slug = ?", (slug,)).fetchone()
            cls.tenant_id = str(trow["id"])
            c.execute(
                "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("lc-voice", cls.tenant_id, cls.user_id, hash_token("VOICELINK1"), "2999-01-01T00:00:00Z", NOW),
            )

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        self.sent: list[tuple[str, str]] = []
        tg._seen_updates.clear()
        self._counter = itertools.count(1)

        def _stub_reply(conn, tenant_id, conversation_id, user_id=None):
            return (f"stub-reply-{next(self._counter)}", [])

        self._patches = [
            mock.patch.object(conv_api, "_generate_chat_reply", side_effect=_stub_reply),
            mock.patch.object(conv_api, "maybe_autotitle", return_value=None),
            mock.patch.object(conv_api, "_extract_memory_candidates", return_value=[]),
            mock.patch.object(tg, "_try_phone", return_value=None),
            mock.patch.object(tg, "send_typing", lambda *a, **k: None),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

    def send(self, chat_id: str, text: str) -> None:
        self.sent.append((chat_id, text))

    def _ensure_linked(self) -> None:
        with db_session() as c:
            row = c.execute("SELECT id FROM telegram_links WHERE tenant_id = ? AND chat_id = ? AND revoked_at IS NULL", (self.tenant_id, str(CHAT_ID))).fetchone()
        if not row:
            self._turn({"update_id": 700 + next(self._counter), "message": {"text": "/start VOICELINK1", "chat": {"id": CHAT_ID, "type": "private"}}})

    def _turn(self, update: dict) -> str:
        return tg.process_update(update, "voice-slice", _req(), self.send)

    def test_voice_transcribed_and_answered(self) -> None:
        self._ensure_linked()
        with mock.patch.object(tg, "_download_telegram_file", return_value=b"fake-opus"), \
             mock.patch.object(tg, "_default_transcribe", return_value="شو الطقس اليوم"), \
             mock.patch.object(tg, "_maybe_send_voice") as mv:
            self.assertEqual(self._turn(_voice_update(701)), "replied")
        # The transcript reached the chat path; the turn was flagged for a
        # voice reply (user_sent_voice=True threaded into should_speak).
        self.assertTrue(mv.called)
        self.assertTrue(mv.call_args.kwargs.get("user_sent_voice"))
        self.assertEqual(self.sent[-1][0], str(CHAT_ID))
        self.assertTrue(self.sent[-1][1].startswith("stub-reply-"))

    def test_voice_download_failure_honest(self) -> None:
        self._ensure_linked()
        with mock.patch.object(tg, "_download_telegram_file", return_value=None):
            self.assertEqual(self._turn(_voice_update(702, "bad")), "voice_download_failed")
        self.assertIn("تسجيل", self.sent[-1][1])

    def test_voice_unclear_honest(self) -> None:
        self._ensure_linked()
        with mock.patch.object(tg, "_download_telegram_file", return_value=b"x"), \
             mock.patch.object(tg, "_default_transcribe", return_value="[غير مفهوم]"):
            self.assertEqual(self._turn(_voice_update(703, "muffled")), "voice_unclear")
        self.assertIn("التسجيل", self.sent[-1][1])


class TestFormatHandling(unittest.TestCase):
    def test_ogg_opus_real_conversion(self) -> None:
        """End-to-end format handling: real ffmpeg wav -> OGG/Opus, codec verified."""
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg not installed")
        from voice.voice import to_ogg_opus

        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "in.wav", Path(d) / "out.ogg"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(src)], check=True)
            asyncio.run(to_ogg_opus(src, dst))
            data = dst.read_bytes()
            self.assertEqual(data[:4], b"OggS", "output is not an OGG container")
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(dst)],
                                   capture_output=True, text=True)
            self.assertIn("opus", probe.stdout, probe.stdout)

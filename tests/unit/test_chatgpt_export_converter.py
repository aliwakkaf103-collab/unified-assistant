"""Unit test for the ChatGPT export -> markdown converter (stage 2 tooling)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SCRIPT = ROOT_DIR / "scripts" / "convert_chatgpt_export.py"


class TestConvertChatGptExport(unittest.TestCase):
    def _fixture(self) -> list[dict]:
        return [
            {
                "title": "خطة المشروع",
                "create_time": 1733000000,
                "mapping": {
                    "root": {"id": "root", "parent": None, "children": ["a1"], "message": None},
                    "a1": {"id": "a1", "parent": "root", "children": ["b1"],
                           "message": {"author": {"role": "system"}, "content": {"content_type": "text", "parts": ["sys"]}}},
                    "b1": {"id": "b1", "parent": "a1", "children": ["c1"],
                           "message": {"author": {"role": "user"}, "content": {"content_type": "text", "parts": ["مرحبا"]}}},
                    "c1": {"id": "c1", "parent": "b1", "children": [],
                           "message": {"author": {"role": "assistant"}, "content": {"content_type": "text", "parts": ["أهلين"]}}},
                },
            },
            {"title": "empty", "mapping": {"r": {"id": "r", "parent": None, "children": [], "message": None}}},
        ]

    def test_zip_and_json_inputs_skip_empty_and_system(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "conversations.json").write_text(json.dumps(self._fixture(), ensure_ascii=False), encoding="utf-8")
            with zipfile.ZipFile(tmp / "export.zip", "w") as zf:
                zf.write(tmp / "conversations.json", "conversations.json")
            for src in (tmp / "export.zip", tmp / "conversations.json"):
                out = tmp / ("out-zip" if src.suffix == ".zip" else "out-json")
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), "--input", str(src), "--out-dir", str(out)],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                files = sorted(out.glob("*.md"))
                self.assertEqual(len(files), 1)
                body = files[0].read_text(encoding="utf-8")
                self.assertIn("خطة المشروع", body)
                self.assertIn("## علي", body)
                self.assertIn("## المساعد", body)
                self.assertNotIn("sys", body)


if __name__ == "__main__":
    unittest.main()

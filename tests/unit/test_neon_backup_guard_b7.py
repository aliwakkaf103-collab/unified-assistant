"""neon_backup.py: an empty or unlistable dump must not be reported as a good backup, and the plaintext dump never stays on disk."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("neon_backup", ROOT / "scripts" / "neon_backup.py")
nb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nb)


def _run_factory(list_out: str, list_rc: int = 0):
    def fake_run(cmd, **kw):
        if cmd[0] == "pg_dump":
            Path(cmd[cmd.index("-f") + 1]).write_bytes(b"PGDMP-fake")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[0] == "pg_restore":
            return subprocess.CompletedProcess(cmd, list_rc, list_out, "")
        if cmd[0] == "openssl":
            Path(cmd[cmd.index("-out") + 1]).write_bytes(b"enc")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(cmd)
    return fake_run


class TestNeonBackupGuard(unittest.TestCase):
    def _main(self, list_out: str, list_rc: int = 0):
        reports = []
        with tempfile.TemporaryDirectory() as d:
            key, pw = Path(d, "k"), Path(d, "p")
            key.write_text("k")
            pw.write_text("p")
            argv = ["neon_backup.py", "--key-file", str(key), "--pass-file", str(pw), "--out", d,
                    "--report-url", "https://x.invalid/r", "--report-token-file", str(key)]
            env = {"NEON_PROJECT": "p", "NEON_BRANCH": "b"}
            with patch.object(sys, "argv", argv), patch.dict(os.environ, env), \
                 patch.object(nb, "neon", return_value={"uri": "postgresql://u@h/d"}), \
                 patch.object(nb.subprocess, "run", side_effect=_run_factory(list_out, list_rc)), \
                 patch.object(nb, "report", side_effect=lambda u, t, p: reports.append(p)):
                rc = nb.main()
            left = [f for f in os.listdir(d) if f.endswith(".dump")]
        return rc, reports, left

    def test_dump_with_too_few_tables_is_rejected(self):
        rc, reports, left = self._main("1; 1 TABLE DATA public users x\n")
        self.assertEqual(rc, 1)
        self.assertEqual(reports, [{"ok": False}])
        self.assertEqual(left, [], "plaintext dump removed")

    def test_unlistable_dump_is_rejected(self):
        rc, reports, _ = self._main("", list_rc=1)
        self.assertEqual((rc, reports), (1, [{"ok": False}]))

    def test_full_dump_reports_ok(self):
        listing = "\n".join(f"{i}; 0 0 TABLE DATA public t{i} x" for i in range(40))
        rc, reports, left = self._main(listing)
        self.assertEqual(rc, 0)
        self.assertTrue(reports and reports[0]["ok"] and reports[0]["table_data_entries"] == 40)
        self.assertEqual(left, [])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.log_redaction import redact_text  # noqa: E402
from policies import contains_secret  # noqa: E402

# Built at runtime so no literal key-shaped string sits in the repo.
LEAKY = [
    "key is " + "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2",
    "sk-" + "ant-api03-" + "Zx9_Yw8-Vu7Ts6Rq5Po4Nm3L",
    "gho_" + "A" * 24,
    "github_pat_" + "11ABCDEFG0" + "abcdefghijklmnop12",
    "AIza" + "Sy" + "A" * 33,
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "Authorization: Bearer " + "abcDEF1234567890xyz.tok",
    "eyJ" + "hbGciOiJI" + ".eyJzdWIiOiIx" + ".abcdefghijkl",
]
BENIGN = [
    "Plan the task-management-system-overview migration for next quarter",
    "disk-encryption-configuration-checklist-v2",
    "The bearer of this memo is a courier",
    "Summarize the AKIAKI project notes",
    "hello world",
]


class TestSecretPatterns(unittest.TestCase):
    def test_modern_keys_detected_and_redacted(self):
        for text in LEAKY:
            self.assertTrue(contains_secret(text), text[:20])
            self.assertIn("[REDACTED]", redact_text(text))

    def test_benign_text_not_flagged(self):
        for text in BENIGN:
            self.assertFalse(contains_secret(text), text)


if __name__ == "__main__":
    unittest.main()

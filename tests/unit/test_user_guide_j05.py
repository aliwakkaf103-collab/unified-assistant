from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
import re  # noqa: E402

DOC = (ROOT_DIR / "docs" / "USER_GUIDE_AR.md").read_text(encoding="utf-8")


class TestGuide(unittest.TestCase):
    def test_has_core_sections(self):
        for heading in ("الدخول", "المحادثة", "الذاكرة", "المهام والمستندات", "قريبًا"):
            self.assertIn(heading, DOC)

    def test_is_mostly_arabic(self):
        arabic = len(re.findall(r"[\u0600-\u06FF]", DOC))
        latin = len(re.findall(r"[A-Za-z]", DOC))
        self.assertGreater(arabic, 5 * latin)

    def test_no_technical_secrets_or_internal_urls(self):
        self.assertNotRegex(DOC, r"(ghp_|sk-[A-Za-z0-9]{20}|API_KEY|localhost)")

    def test_promised_login_options_exist_in_api(self):
        os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/a30_guide.db")
        from app.main import app

        paths = {r.path for r in app.routes if hasattr(r, "path")}
        for needed in ("/api/v1/auth/register/code", "/api/v1/auth/google/exchange", "/api/v1/auth/password-reset/request"):
            self.assertIn(needed, paths)


if __name__ == "__main__":
    unittest.main()

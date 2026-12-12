"""Bidi isolation for transactional mail templates (P02 follow-up).

User-controlled values (display name, tenant name) interpolated into mail
bodies are wrapped in Unicode FSI/PDI so mixed Arabic/English lines keep
their word order in mail clients (same pattern as share_summary).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.mail_templates import FSI, PDI, render_template  # noqa: E402


class TestMailBidiIsolation(unittest.TestCase):
    def test_login_code_isolates_name(self) -> None:
        rendered = render_template("login_code", display_name="علي", code="123456")
        self.assertIn(f"Hello {FSI}علي{PDI},", rendered.body)
        self.assertNotIn("Hello علي,", rendered.body)
        # Code stays plain ASCII on an LTR line.
        self.assertIn("code is: 123456", rendered.body)

    def test_register_code_isolates_name(self) -> None:
        rendered = render_template("register_code", display_name="Ali", code="654321")
        self.assertIn(f"Hello {FSI}Ali{PDI},", rendered.body)

    def test_password_reset_isolates_name(self) -> None:
        rendered = render_template("password_reset", display_name="علي", reset_url="https://app.example/#reset?token=x")
        self.assertIn(f"Hello {FSI}علي{PDI},", rendered.body)
        # URL stays on its own line, unwrapped.
        self.assertIn("\nhttps://app.example/#reset?token=x\n", rendered.body)

    def test_welcome_isolates_name_and_tenant_in_arabic_lines(self) -> None:
        rendered = render_template("welcome", display_name="Ali", tenant_name="Acme HQ")
        self.assertIn(f"مرحباً {FSI}Ali{PDI}،", rendered.body)
        self.assertIn(f"مساحة العمل الخاصة بك: {FSI}Acme HQ{PDI}", rendered.body)

    def test_empty_name_falls_back_without_isolate(self) -> None:
        rendered = render_template("login_code", display_name="", code="123456")
        self.assertIn(f"Hello {FSI}there{PDI},", rendered.body)


if __name__ == "__main__":
    unittest.main()

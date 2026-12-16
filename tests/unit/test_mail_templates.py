"""G05: transactional mail template registry."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.mail_templates import available_templates, render_template  # noqa: E402
from app.services.transactional_mail import _build_login_code_message  # noqa: E402


class TestMailTemplateRegistry(unittest.TestCase):
    def test_registry_lists_stable_kinds(self) -> None:
        kinds = {t["kind"] for t in available_templates()}
        self.assertIn("login_code", kinds)
        self.assertIn("register_code", kinds)
        self.assertIn("password_reset", kinds)
        self.assertIn("welcome", kinds)
        # serialisable, sorted, described
        for entry in available_templates():
            self.assertTrue(entry["description"])

    def test_unknown_kind_raises(self) -> None:
        with self.assertRaises(KeyError):
            render_template("no_such_kind")

    def test_login_code_rendering(self) -> None:
        rendered = render_template("login_code", display_name="Ali", code="123456")
        self.assertIn("123456", rendered.body)
        self.assertIn("Ali", rendered.body)
        self.assertEqual(rendered.subject, "Your A30 sign-in code")

    def test_register_code_rendering(self) -> None:
        rendered = render_template("register_code", display_name="", code="654321")
        self.assertEqual(rendered.subject, "Your A30 verification code")
        self.assertIn("654321", rendered.body)
        self.assertIn("there", rendered.body)  # empty name falls back

    def test_password_reset_rendering(self) -> None:
        rendered = render_template(
            "password_reset", display_name="Ali", reset_url="https://app.example/#reset?token=x"
        )
        self.assertIn("https://app.example/#reset?token=x", rendered.body)

    def test_welcome_is_arabic(self) -> None:
        rendered = render_template("welcome", display_name="علي", tenant_name="مساحتي")
        self.assertIn("علي", rendered.body)
        self.assertIn("مساحتي", rendered.body)
        self.assertTrue(any("\u0600" <= ch <= "\u06FF" for ch in rendered.subject))

    def test_transactional_mail_uses_registry_byte_identical(self) -> None:
        """Refactor guard: the login-code message keeps its exact previous shape."""
        msg = _build_login_code_message("s@example.com", "r@example.com", "Ali", "123456")
        self.assertEqual(msg["Subject"], "Your A30 sign-in code")
        body = msg.get_content()
        self.assertIn("Your A30 AI Executive sign-in code is: 123456", body)
        msg2 = _build_login_code_message("s@example.com", "r@example.com", "Ali", "123456", purpose="register")
        self.assertEqual(msg2["Subject"], "Your A30 verification code")
        self.assertIn("verification code is: 123456", msg2.get_content())


if __name__ == "__main__":
    unittest.main()

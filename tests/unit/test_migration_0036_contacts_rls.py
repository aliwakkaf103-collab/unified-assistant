"""0036: contacts RLS migration shape - user_id GUC policy, enable+force, contacts only."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "migrations/versions"))

import importlib  # noqa: E402


class TestContactsRlsMigration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m = importlib.import_module("0036_contacts_rls")
        cls.src = (ROOT_DIR / "migrations/versions/0036_contacts_rls.py").read_text()

    def test_chain(self) -> None:
        self.assertEqual(self.m.down_revision, "0035_conversation_state")

    def test_policy_shape(self) -> None:
        self.assertIn("ENABLE ROW LEVEL SECURITY", self.src)
        self.assertIn("FORCE ROW LEVEL SECURITY", self.src)
        self.assertIn("CREATE POLICY user_isolation ON contacts", self.src)
        self.assertIn("current_setting('app.user_id', true)", self.src)
        self.assertIn("WITH CHECK", self.src)

    def test_scope_is_contacts_only(self) -> None:
        for other in ("users", "tenants", "email_login_codes", "invite_codes", "mail_deliveries", "password_reset_tokens"):
            self.assertNotIn(f"ALTER TABLE {other} ", self.src)
            self.assertNotIn(f"ON {other}\n", self.src)

    def test_grant_present(self) -> None:
        self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON contacts TO ai_app_user", self.src)


if __name__ == "__main__":
    unittest.main()

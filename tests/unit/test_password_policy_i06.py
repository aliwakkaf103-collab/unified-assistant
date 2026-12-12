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
from policies.password_policy import check_password, check_signup_password  # noqa: E402


class TestPolicy(unittest.TestCase):
    def test_short(self):
        self.assertIn("too_short", check_password("Ab1!xyz"))

    def test_common_variants(self):
        for pw in ("password123", "Password123", "p@ssw0rd", "qwertyuiop", "1234567890"):
            self.assertIn("common_password", check_password(pw), pw)

    def test_too_simple_vs_passphrase(self):
        self.assertIn("too_simple", check_password("alllowercaseletters"[:12]))
        self.assertEqual(check_password("correct horse battery staple"), [])

    def test_good_password(self):
        self.assertEqual(check_password("Tg7#kLm9!qZ2"), [])

    def test_identity(self):
        self.assertIn("contains_identity", check_password("omar.haddad-Strong9!", email="omar.haddad@example.com"))
        self.assertIn("contains_identity", check_password("Haddad-Strong9!x", display_name="Omar Haddad"))
        self.assertNotIn("contains_identity", check_password("Tg7#kLm9!qZ2", email="omar@x.com", display_name="Om"))

    def test_repeated_and_long(self):
        self.assertIn("repeated_chars", check_password("a" * 12))
        self.assertIn("too_long", check_password("Aa1!" * 40))

    def test_empty_and_none_safe(self):
        self.assertIn("too_short", check_password(""))
        self.assertIn("too_short", check_password(None))

    def test_signup_rules_common_and_email(self):
        self.assertEqual(check_signup_password("Password123", email="a@b.co"), ["common_password"])
        self.assertIn("contains_identity", check_signup_password("xx-omar.haddad@example.com-9Z", email="Omar.Haddad@example.com"))
        self.assertIn("contains_identity", check_signup_password("Haddad-Strong9!x", email="haddad@example.com"))
        self.assertEqual(check_signup_password("Tg7#kLm9!qZ2", email="omar.haddad@example.com"), [])
        self.assertEqual(check_signup_password("short", email="a@b.co"), [])  # length stays with the contract


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("packages/policies", "packages/domain"):
    sys.path.insert(0, str(ROOT / pkg))

from policies import contains_secret  # noqa: E402


class PemSecretTest(unittest.TestCase):
    def test_private_key_headers_are_secrets(self):
        for header in (
            "-----BEGIN RSA PRIVATE KEY-----",
            "-----BEGIN PRIVATE KEY-----",
            "-----BEGIN EC PRIVATE KEY-----",
            "-----BEGIN OPENSSH PRIVATE KEY-----",
            "-----BEGIN ENCRYPTED PRIVATE KEY-----",
            "-----BEGIN PGP PRIVATE KEY BLOCK-----",
        ):
            self.assertTrue(contains_secret(f"note\n{header}\nMIIE..."), header)

    def test_public_material_and_prose_are_not_flagged(self):
        self.assertFalse(contains_secret("-----BEGIN PUBLIC KEY-----\nMIIB"))
        self.assertFalse(contains_secret("-----BEGIN CERTIFICATE-----\nMIIB"))
        self.assertFalse(contains_secret("my private key is in the safe"))


if __name__ == "__main__":
    unittest.main()

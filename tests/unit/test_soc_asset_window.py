"""SOC asset authorization window: probing showed POST /soc/assets accepted a
garbage authorized_until; is_past() fails open on unparseable text, so the
asset's monitoring authorization would never expire. The contract now requires
a parseable ISO 8601 datetime."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import AuthorizedAssetCreateRequest  # noqa: E402

BASE = {
    "asset_type": "domain",
    "identifier": "example.com",
    "display_name": "site",
    "authorization_proof": "i own it 12345",
}


class TestSocAssetWindow(unittest.TestCase):
    def test_garbage_date_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            AuthorizedAssetCreateRequest(**BASE, authorized_until="garbage!!!")

    def test_past_date_accepted(self) -> None:
        # Deliberate: past dates are allowed at creation and auto-expire at the
        # first event ingest (covered by tests/security/test_soc_defensive_p8.py).
        AuthorizedAssetCreateRequest(**BASE, authorized_until="2020-01-01T00:00:00Z")

    def test_future_date_accepted(self) -> None:
        req = AuthorizedAssetCreateRequest(**BASE, authorized_until="2099-01-01T00:00:00Z")
        self.assertTrue(req.authorized_until.endswith("Z"))
        # naive ISO without timezone also accepted, treated as UTC
        AuthorizedAssetCreateRequest(**BASE, authorized_until="2099-06-01T00:00:00")


if __name__ == "__main__":
    unittest.main()

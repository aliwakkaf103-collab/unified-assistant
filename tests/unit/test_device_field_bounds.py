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

from contracts import DeviceEnrollRequest  # noqa: E402


class TestDeviceFieldBounds(unittest.TestCase):
    def test_bounds(self) -> None:
        base = {"platform": "web", "device_name": "d"}
        DeviceEnrollRequest(**base, model="m" * 120, os_version="v" * 64, capabilities={"a": "x" * 100})
        for extra in ({"model": "m" * 121}, {"os_version": "v" * 65}, {"capabilities": {"a": "x" * 9000}}):
            with self.assertRaises(ValidationError):
                DeviceEnrollRequest(**base, **extra)


if __name__ == "__main__":
    unittest.main()

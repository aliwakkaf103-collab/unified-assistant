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
import importlib.util  # noqa: E402


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod
import io  # noqa: E402
import json  # noqa: E402
import urllib.error  # noqa: E402

mod = load_script("smoke_with_auth")


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestLogin(unittest.TestCase):
    def test_returns_token_and_posts_json(self):
        seen = {}

        def opener(req, timeout):
            seen["url"], seen["data"] = req.full_url, json.loads(req.data)
            return _Resp(json.dumps({"data": {"access_token": "tok123"}}).encode())

        self.assertEqual(mod.login("https://x", "a@b.c", "pw", opener=opener), "tok123")
        self.assertEqual(seen["url"], "https://x/api/v1/auth/session")
        self.assertEqual(seen["data"], {"email": "a@b.c", "password": "pw"})

    def test_rejected_login_does_not_leak_password(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 401, "no", {}, io.BytesIO(b"{}"))

        with self.assertRaises(RuntimeError) as cm:
            mod.login("https://x", "a@b.c", "s3cret-pw", opener=opener)
        self.assertNotIn("s3cret-pw", str(cm.exception))
        self.assertIn("401", str(cm.exception))

    def test_missing_token(self):
        with self.assertRaises(RuntimeError):
            mod.login("https://x", "a", "b", opener=lambda r, timeout: _Resp(b'{"data": {}}'))

    def test_main_requires_credentials(self):
        os.environ.pop("A30_SMOKE_EMAIL", None)
        self.assertEqual(mod.main(), 2)


if __name__ == "__main__":
    unittest.main()

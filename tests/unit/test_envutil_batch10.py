import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.envutil import env_float, env_int  # noqa: E402


class TestEnvUtil(unittest.TestCase):
    def test_valid_values(self):
        with mock.patch.dict(os.environ, {"X_N": "42", "X_F": " 2.5 "}):
            self.assertEqual(env_int("X_N", 1), 42)
            self.assertEqual(env_float("X_F", 1), 2.5)

    def test_bad_or_empty_values_fall_back(self):
        with mock.patch.dict(os.environ, {"X_A": "15m", "X_B": "", "X_C": "nan", "X_D": "inf"}):
            self.assertEqual(env_int("X_A", 7), 7)
            self.assertEqual(env_int("X_B", 7), 7)
            self.assertEqual(env_float("X_C", 1.5), 1.5)
            self.assertEqual(env_float("X_D", 1.5), 1.5)
        self.assertEqual(env_int("X_MISSING", 9), 9)

    def test_clamp(self):
        with mock.patch.dict(os.environ, {"X_N": "500"}):
            self.assertEqual(env_int("X_N", 1, 1, 50), 50)
            self.assertEqual(env_int("X_N", 1, 600, 900), 600)

    def test_api_modules_boot_with_garbage_env(self):
        env = {**os.environ, "RATE_LIMIT_PER_MINUTE": "lots", "AUTH_RATE_LIMIT_PER_MINUTE": "", "ACCESS_TOKEN_TTL_SECONDS": "15m",
               "VOICE_MAX_CONCURRENT": "x", "READYZ_DB_CACHE_SECONDS": "soon", "A30_MONITORS_MIN_INTERVAL_MINUTES": "??", "A30_CREDENTIAL_SWEEP_MARGIN_DAYS": "two weeks", "A30_BUDGET_WARN_PCT": "most"}
        code = ("import sys\n"
                "for p in ('apps/api','apps/worker','packages/domain','packages/contracts','packages/policies','packages/providers'):\n"
                "    sys.path.insert(0, p)\n"
                "from app import rate_limit, config, monitors_api, system_api\nfrom app.services import credential_sweep, budget_warnings\nassert credential_sweep.MARGIN_DAYS == 14 and budget_warnings.DEFAULT_WARN_PCT == 80\n"
                "print(rate_limit.__name__, config.__name__)\n")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT_DIR, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-500:])


if __name__ == "__main__":
    unittest.main()

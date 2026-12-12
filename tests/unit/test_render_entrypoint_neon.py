"""Render entrypoint: a completed Neon migration must not need the Render source.

The Render Postgres expires (and a new host never has one). When
A30_NEON_MIGRATION_URL is set and the migration marker on Neon is completed,
boot must skip the Render source entirely: MIGRATION_DATABASE_URL optional,
alembic and runtime pointed at Neon, migrate_render_to_neon never called.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("", "apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg) if pkg else str(ROOT_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)

import infra.backup.migrate_render_to_neon as mig  # noqa: E402
import render_entrypoint  # noqa: E402  (apps/api on sys.path)

NEON = "postgresql://neon_owner:secret@ep-cool-123.eu-central-1.aws.neon.tech/neondb?sslmode=require"
RENDER = "postgresql://render_owner:secret@dpg-abc.render.com/a30_ai_platform_db"
PW = "x" * 24


class _FakeProc:
    def poll(self):
        return 0  # immediate exit so main() returns via SystemExit(0)

    def terminate(self):
        pass

    def wait(self, timeout=None):
        return 0


class BootCase(unittest.TestCase):
    def setUp(self) -> None:
        self.migrate_calls: list[tuple] = []
        self.completed_calls: list[str] = []
        self.run_calls: list[dict] = []
        self.popen_envs: list[dict] = []

        for key in ("MIGRATION_DATABASE_URL", "POSTGRES_APP_PASSWORD", "DB_HOST", "DB_PORT", "DB_NAME",
                    "A30_NEON_MIGRATION_URL", "A30_MAINTENANCE_MODE", "A30_WORKER_DISABLED", "DATABASE_URL", "PORT"):
            os.environ.pop(key, None)
        os.environ["POSTGRES_APP_PASSWORD"] = PW
        os.environ["A30_MAINTENANCE_MODE"] = "true"  # skip the worker Popen

        self._patches = [
            mock.patch.object(mig, "migrate_render_to_neon", side_effect=lambda *a: self.migrate_calls.append(a)),
            mock.patch.object(mig, "migration_already_completed", side_effect=lambda url: self.completed_calls.append(url) or self._completed),
            mock.patch.object(render_entrypoint.subprocess, "run", side_effect=lambda *a, **k: self.run_calls.append(k)),
            mock.patch.object(render_entrypoint.subprocess, "Popen", side_effect=lambda *a, **k: self.popen_envs.append(k.get("env", {})) or _FakeProc()),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)
        self._completed = False

    def _boot(self) -> SystemExit:
        with self.assertRaises(SystemExit) as ctx:
            render_entrypoint.main()
        return ctx.exception

    def test_completed_marker_skips_render_source_entirely(self) -> None:
        self._completed = True
        os.environ["A30_NEON_MIGRATION_URL"] = NEON
        # No MIGRATION_DATABASE_URL, no DB_HOST/DB_NAME: the new host has none.
        exit_ = self._boot()
        self.assertEqual(exit_.code, 0)
        self.assertEqual(self.completed_calls, [NEON])
        self.assertEqual(self.migrate_calls, [], "source must not be touched once the marker is complete")
        self.assertEqual(self.run_calls[1]["env"]["DATABASE_URL"], NEON, "alembic must run against Neon")
        api_env = self.popen_envs[0]
        runtime_url = api_env["DATABASE_URL"]
        self.assertTrue(runtime_url.startswith("postgresql://ai_app_user:"), runtime_url)
        self.assertIn("ep-cool-123.eu-central-1.aws.neon.tech", runtime_url)
        self.assertIn("/neondb", runtime_url)

    def test_completed_marker_ignores_even_a_set_dead_render_url(self) -> None:
        self._completed = True
        os.environ["A30_NEON_MIGRATION_URL"] = NEON
        os.environ["MIGRATION_DATABASE_URL"] = "postgresql://nobody:x@render-gone.invalid/a30_ai_platform_db"
        exit_ = self._boot()
        self.assertEqual(exit_.code, 0)
        self.assertEqual(self.migrate_calls, [], "a configured-but-dead source must still be skipped")

    def test_incomplete_marker_still_requires_render_url(self) -> None:
        self._completed = False
        os.environ["A30_NEON_MIGRATION_URL"] = NEON
        exit_ = self._boot()
        self.assertNotEqual(exit_.code, 0)
        self.assertIn("MIGRATION_DATABASE_URL", str(exit_.code))

    def test_incomplete_marker_runs_migration_then_boots_neon(self) -> None:
        self._completed = False
        os.environ["A30_NEON_MIGRATION_URL"] = NEON
        os.environ["MIGRATION_DATABASE_URL"] = RENDER
        exit_ = self._boot()
        self.assertEqual(exit_.code, 0)
        self.assertEqual(self.migrate_calls, [(RENDER, NEON, PW)])
        self.assertEqual(self.run_calls[1]["env"]["DATABASE_URL"], NEON)

    def test_without_neon_render_url_still_required(self) -> None:
        exit_ = self._boot()
        self.assertNotEqual(exit_.code, 0)
        self.assertIn("MIGRATION_DATABASE_URL", str(exit_.code))

    def test_without_neon_runtime_uses_db_host(self) -> None:
        os.environ["MIGRATION_DATABASE_URL"] = RENDER
        os.environ["DB_HOST"] = "dpg-abc.render.com"
        os.environ["DB_NAME"] = "a30_ai_platform_db"
        exit_ = self._boot()
        self.assertEqual(exit_.code, 0)
        self.assertEqual(self.run_calls[1]["env"]["DATABASE_URL"], RENDER)
        self.assertIn("dpg-abc.render.com", self.popen_envs[0]["DATABASE_URL"])

    def test_without_neon_runtime_derives_host_port_database_and_tls(self) -> None:
        url = "postgresql://owner:secret@db.example.test:5440/pilot%20db?sslmode=require"
        os.environ["MIGRATION_DATABASE_URL"] = url
        self.assertEqual(self._boot().code, 0)
        asserted = f"postgresql://ai_app_user:{PW}@db.example.test:5440/pilot%20db?sslmode=require"
        self.assertEqual(self.run_calls[0]["env"]["DATABASE_URL"], asserted)
        self.assertEqual(self.run_calls[1]["env"]["DATABASE_URL"], url)
        self.assertEqual(self.popen_envs[0]["DATABASE_URL"], asserted)

    def test_invalid_neon_url_rejected(self) -> None:
        os.environ["A30_NEON_MIGRATION_URL"] = "http://not-a-db"
        exit_ = self._boot()
        self.assertNotEqual(exit_.code, 0)
        self.assertIn("A30_NEON_MIGRATION_URL", str(exit_.code))

    def test_worker_disabled_flag_runs_api_only_without_maintenance_mode(self) -> None:
        self._completed = True
        os.environ["A30_NEON_MIGRATION_URL"] = NEON
        os.environ["A30_MAINTENANCE_MODE"] = "false"
        os.environ["A30_WORKER_DISABLED"] = "true"
        self.assertEqual(self._boot().code, 0)
        self.assertEqual(len(self.popen_envs), 1, "only the API process may start")

    def test_worker_starts_by_default(self) -> None:
        self._completed = True
        os.environ["A30_NEON_MIGRATION_URL"] = NEON
        os.environ["A30_MAINTENANCE_MODE"] = "false"
        self.assertEqual(self._boot().code, 0)
        self.assertEqual(len(self.popen_envs), 2, "worker and API both start")


if __name__ == "__main__":
    unittest.main()

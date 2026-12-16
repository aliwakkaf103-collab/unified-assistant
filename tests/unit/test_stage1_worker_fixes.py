"""Regression tests for the stage-1 worker/audit fixes found by live end-to-end runs.

Covers three real bugs that only appeared with the worker running against
PostgreSQL with RLS as the app role and a live Gemini key:
1. SET LOCAL ROLE / set_config(..., true) are transaction-local, so the worker
   lost its user/tenant context after conn.commit() and subsequent statements
   violated RLS. DBConnection now re-applies context on commit/rollback.
2. record_audit_event passed tool names (non-UUID) into the UUID resource_id
   column, aborting the transaction. Non-UUID ids now move to metadata.
3. DEFAULT_MODEL_CATALOG referenced gemini-2.5 models that return 404 for new
   API keys. The catalog must only list models verified to serve new keys.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import DBConnection  # noqa: E402
from app.helpers import record_audit_event  # noqa: E402
from providers.router import DEFAULT_MODEL_CATALOG  # noqa: E402


class _FakePGConn:
    """Minimal stand-in for a psycopg connection recording statements."""

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.commits = 0
        self.rollbacks = 0

    def execute(self, sql, params=()):
        self.statements.append(str(sql))
        return None

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        pass


class _RecordingConn:
    """Stand-in for DBConnection capturing INSERT params from record_audit_event."""

    def __init__(self) -> None:
        self.last_params = None

    def execute(self, sql, params=None):
        if "INSERT INTO audit_events" in sql:
            self.last_params = params
        return self

    def fetchone(self):
        # audit_chain_heads read: the chain head row
        return {"last_seq": 1, "last_hash": ""}


class TestDBContextRestore(unittest.TestCase):
    def test_commit_reapplies_user_and_tenant_context(self) -> None:
        raw = _FakePGConn()
        conn = DBConnection(raw, "postgresql")
        conn.set_user_context("user-1")
        conn.set_tenant_context("tenant-1")
        before = len(raw.statements)
        conn.commit()
        after = raw.statements[before:]
        # Context statements must be re-issued after the commit opened a new transaction.
        self.assertTrue(any("set_config('app.user_id'" in s for s in after))
        self.assertTrue(any("set_config('app.tenant_id'" in s for s in after))

    def test_rollback_reapplies_context(self) -> None:
        raw = _FakePGConn()
        conn = DBConnection(raw, "postgresql")
        conn.set_user_context("user-1")
        before = len(raw.statements)
        conn.rollback()
        after = raw.statements[before:]
        self.assertTrue(any("set_config('app.user_id'" in s for s in after))

    def test_sqlite_dialect_is_unaffected(self) -> None:
        raw = _FakePGConn()
        conn = DBConnection(raw, "sqlite")
        conn.set_user_context("user-1")
        before = len(raw.statements)
        conn.commit()
        self.assertEqual(len(raw.statements), before)


class TestAuditResourceId(unittest.TestCase):
    def test_non_uuid_resource_id_moves_to_metadata(self) -> None:
        conn = _RecordingConn()
        record_audit_event(
            conn,
            tenant_id="t1",
            actor_type="agent",
            actor_id=None,
            action="tool.execute",
            resource_type="tool",
            resource_id="knowledge_search",
            outcome="success",
        )
        params = conn.last_params
        # resource_id is the 7th INSERT value
        self.assertIsNone(params[6])
        metadata = json.loads(params[10])
        self.assertEqual(metadata["resource_ref"], "knowledge_search")

    def test_uuid_resource_id_is_kept(self) -> None:
        conn = _RecordingConn()
        record_audit_event(
            conn,
            tenant_id="t1",
            actor_type="agent",
            actor_id=None,
            action="task.update",
            resource_type="task",
            resource_id="3E8F047C-7796-4023-9CAE-09DA372C80D9",
            outcome="success",
        )
        self.assertEqual(conn.last_params[6], "3e8f047c-7796-4023-9cae-09da372c80d9")


class TestModelCatalogLiveNames(unittest.TestCase):
    def test_no_retired_gemini_25_models(self) -> None:
        for profile in DEFAULT_MODEL_CATALOG:
            self.assertNotIn(
                "gemini-2.5",
                profile.model_id,
                "gemini-2.5 models return 404 for new API keys and must not be in the catalog",
            )

    def test_gemini_models_are_verified_live_names(self) -> None:
        verified = {"gemini-3.5-flash-lite", "gemini-flash-lite-latest"}
        gemini_models = {p.model_id for p in DEFAULT_MODEL_CATALOG if p.provider == "gemini"}
        self.assertTrue(gemini_models, "catalog must contain at least one gemini model")
        self.assertLessEqual(gemini_models, verified)

    def test_gemini_tier_coverage(self) -> None:
        tiers = {p.quality_tier for p in DEFAULT_MODEL_CATALOG if p.provider == "gemini"}
        self.assertIn(1, tiers)
        self.assertIn(2, tiers)


if __name__ == "__main__":
    unittest.main()

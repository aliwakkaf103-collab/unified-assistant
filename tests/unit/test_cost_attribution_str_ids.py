from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.cost_attribution import attribute_costs  # noqa: E402


class _Conn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        rows = self.rows

        class _C:
            def fetchall(self_inner):
                return rows

        return _C()


class TestCostAttributionIds(unittest.TestCase):
    def test_uuid_task_ids_serialize_and_aggregate(self):
        t = uuid4()
        rows = [
            {"agent_key": "research", "task_id": t, "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.25, "is_actual": True},
            {"agent_key": "research", "task_id": uuid4().__class__(str(t)), "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.75, "is_actual": False},
        ]
        out = attribute_costs(_Conn(rows), tenant_id="t")
        json.dumps(out)
        self.assertEqual(out["top_tasks"], [{"task_id": str(t), "cost_usd": 1.0}])
        self.assertEqual(out["agents"][0]["estimated_calls"], 1)


if __name__ == "__main__":
    unittest.main()

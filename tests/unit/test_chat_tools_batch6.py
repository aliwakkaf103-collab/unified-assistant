"""Program batch 6: 23 more read-only chat gateway operations."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import chat_actions as ca  # noqa: E402
from app import answer_quality, phone_nl  # noqa: E402

NEW = [
    "soc.assets", "soc.rules", "soc.playbooks", "agents.definitions", "agents.definition_resolved", "agents.evaluations", "agents.instances",
    "agents.messages", "agents.presets", "agents.findings", "automation.get", "documents.tags", "health.ready", "integrations.providers",
    "knowledge.citations", "memory.history", "notifications.relevance", "onboarding.get", "skills.get", "skills.history", "skills.runs",
    "skills.versions", "usage.series",
]
SPEC = yaml.safe_load((ROOT_DIR / "openapi.yaml").read_text())["paths"]


@pytest.mark.parametrize("name", NEW)
def test_op_is_a_read_only_documented_route_listed_in_the_prompt(name):
    method, path, hint, confirm = ca.API_OPS[name]
    assert method == "GET" and confirm is False
    assert "get" in SPEC["/api/v1" + path]
    assert name in phone_nl._SYSTEM
    assert ca.valid({"tool": "api", "args": {"op": name}})
    assert not ca.needs_confirm([{"tool": "api", "args": {"op": name}}])


def test_path_ops_ask_for_the_missing_id_instead_of_calling():
    for name in ("agents.definition_resolved", "agents.evaluations", "memory.history", "skills.get", "skills.history", "skills.runs", "skills.versions"):
        assert "I need the" in ca._api(None, {"op": name, "path": {}})  # type: ignore[arg-type]


def test_prompt_stays_inside_the_budget():
    assert len(phone_nl._SYSTEM) < answer_quality.PROMPT_BUDGET

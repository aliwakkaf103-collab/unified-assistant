"""M7: planner emits handoff_to only behind A30_SUPERVISED_HANDOFF."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
from domain.intent import parse_intent  # noqa: E402
from app.services.planner import build_execution_plan  # noqa: E402
from worker.handoff_gate import check_step  # noqa: E402


def _plan():
    parsed = parse_intent("hello how are you")
    return build_execution_plan(parsed, scope="p", remaining_budget=5.0), parsed


def test_flag_off_no_handoff(monkeypatch):
    monkeypatch.delenv("A30_SUPERVISED_HANDOFF", raising=False)
    plan, _ = _plan()
    assert all(s.handoff_to is None for s in plan.steps)


def test_flag_on_general_gets_allowed_handoff(monkeypatch):
    monkeypatch.setenv("A30_SUPERVISED_HANDOFF", "true")
    plan, parsed = _plan()
    targets = [s.handoff_to for s in plan.steps if s.handoff_to]
    assert targets == ["research"]
    d = plan.to_dict()
    assert any(st.get("handoff_to") == "research" for st in d["steps"])
    assert check_step(task_type_agent="planning_coordination", step={"handoff_to": "research"}, visited={"planning_coordination"}) is None

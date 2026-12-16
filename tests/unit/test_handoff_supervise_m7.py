"""M7 slice 2: supervised handoff decision."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
from worker.agents import supervise_handoff  # noqa: E402


def test_allowed_denied_loop_hops():
    ok = supervise_handoff(from_agent="planning_coordination", to_agent="research", visited_agents={"planning_coordination"})
    assert ok["allowed"] and not ok["escalate"]
    assert supervise_handoff(from_agent="research", to_agent="coding", visited_agents={"research"})["reason"] == "unauthorized"
    assert supervise_handoff(from_agent="planning_coordination", to_agent="research", visited_agents={"research"})["reason"] == "loop"
    assert supervise_handoff(from_agent="planning_coordination", to_agent="research", visited_agents={"a", "b", "c", "d"})["reason"] == "max_hops"

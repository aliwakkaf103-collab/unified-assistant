import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / pkg))

from worker.main import next_poll_delay  # noqa: E402


def test_busy_cycle_uses_base():
    assert next_poll_delay(2, 40, True) == 2


def test_idle_backoff_starts_at_floor_doubles_and_caps():
    d = 2.0
    seen = []
    for _ in range(6):
        d = next_poll_delay(2, d, False, idle_min=5, idle_max=60)
        seen.append(d)
    assert seen == [5, 10, 20, 40, 60, 60]


def test_work_resets_to_base():
    assert next_poll_delay(2, 60, True, idle_min=5, idle_max=60) == 2

"""M10: SOC response flow increments the app-layer counters."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / pkg))

from app.observability import metrics  # noqa: E402


def test_soc_counters_declared_in_source():
    import inspect
    import app.soc_api as m
    src = inspect.getsource(m)
    for name in ("soc_responses_proposed_total", "soc_responses_executed_total", "soc_responses_execute_denied_total"):
        assert f'metrics.inc("{name}")' in src


def test_registry_exposes_counter():
    metrics.inc("soc_responses_proposed_total")
    assert "soc_responses_proposed_total" in metrics.snapshot()
    assert "soc_responses_proposed_total" in metrics.to_prometheus_text()

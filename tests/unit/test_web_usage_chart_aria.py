from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src/subscriber"


def test_usage_bars_have_accessible_values():
    """The 14-day spend bars were bare colored divs; each now exposes its
    day and cost as an accessible name."""
    s = (SRC / "SubscriberUsageChart.tsx").read_text()
    assert 'role="img"' in s
    assert "aria-label={`${b.day}: ${formatUsd(b.cost, 4)}`}" in s

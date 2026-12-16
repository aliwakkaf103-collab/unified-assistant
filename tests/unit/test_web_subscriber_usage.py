"""C07: subscriber usage chart structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_usage_chart_fetches_and_aggregates_usage():
    panel = (WEB / "subscriber" / "SubscriberUsageChart.tsx").read_text()
    assert "/usage" in panel
    assert "cost_usd" in panel
    # Read-only panel.
    for verb in ('method: "POST"', 'method: "PUT"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in panel, verb


def test_lane_c_registry_mounts_usage_chart():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberUsageChart />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_usage_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("subUsageTitle", "subUsageTotal", "subUsageColModel", "subUsageColCost", "subUsageEmpty"):
        assert translations.count(f"{key}:") == 2, key

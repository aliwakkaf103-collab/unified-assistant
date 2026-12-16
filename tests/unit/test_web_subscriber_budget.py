"""C02: subscriber own-budget card structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_subscriber_budget_card_exists_and_fetches_budgets():
    panel = (WEB / "subscriber" / "SubscriberBudgetCard.tsx").read_text()
    assert '"/budgets"' in panel
    assert "apiFetch" in panel
    # Threshold-driven status must use the tenant's warn/critical thresholds.
    assert "warn_threshold_pct" in panel
    assert "critical_threshold_pct" in panel


def test_lane_c_registry_mounts_budget_card():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberBudgetCard />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_budget_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("subBudgetTitle", "subBudgetDaily", "subBudgetMonthly", "subBudgetEmpty"):
        assert translations.count(f"{key}:") == 2, key

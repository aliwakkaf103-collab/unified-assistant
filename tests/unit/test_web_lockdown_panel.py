"""B08: lockdown status panel structure tests (honest read-only scope)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_lockdown_panel_exists_and_reads_public_status():
    panel = (WEB / "admin" / "security" / "LockdownStatusPanel.tsx").read_text()
    assert "/public/status" in panel
    assert "frozen" in panel
    assert "lockdownTitle" in panel


def test_lockdown_panel_is_read_only_by_design():
    panel = (WEB / "admin" / "security" / "LockdownStatusPanel.tsx").read_text()
    # Honest scope: no mutation methods anywhere in the panel.
    for verb in ('method: "POST"', 'method: "PUT"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in panel, verb
    # It must document the env-var toggle path for operators.
    assert "A30_LOCKDOWN" in panel


def test_lane_b_registry_mounts_lockdown_panel():
    registry = (WEB / "admin" / "security" / "index.tsx").read_text()
    assert "LockdownStatusPanel" in registry


def test_translations_cover_lockdown_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in (
        "lockdownTitle",
        "lockdownStateLabel",
        "lockdownActive",
        "lockdownOff",
        "lockdownUnknown",
        "lockdownExplainer",
        "lockdownHowEnable",
        "lockdownHowDisable",
        "lockdownAllowlist",
        "lockdownHonestScope",
        "lockdownRefresh",
    ):
        assert translations.count(f"{key}:") == 2, key

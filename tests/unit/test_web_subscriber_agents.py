"""C08: subscriber agents list structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_agents_list_fetches_instances():
    panel = (WEB / "subscriber" / "SubscriberAgentsList.tsx").read_text()
    assert "/agents/instances" in panel
    assert "last_heartbeat_at" in panel
    for verb in ('method: "POST"', 'method: "PUT"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in panel, verb


def test_lane_c_registry_mounts_agents_list():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberAgentsList />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_agents_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("subAgentsTitle", "subAgentsEmpty", "subAgentsColId", "subAgentsColState", "subAgentsColAutonomy", "subAgentsColHeartbeat", "subAgentsNoHeartbeat"):
        assert translations.count(f"{key}:") == 2, key

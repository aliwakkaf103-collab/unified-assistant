from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_agents():
    s = (SRC / "subscriber/SubscriberAgentsList.tsx").read_text()
    assert ".slice(0, 19).replace" not in s and "formatDateTime(item.last_heartbeat_at, lang)" in s

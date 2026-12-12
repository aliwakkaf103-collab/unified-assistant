"""Privacy: analytics scrubbing and account purge coverage of address-keyed rows."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.analytics import scrub_event  # noqa: E402
from app.services import admin_purge  # noqa: E402


def test_scrub_event_drops_ip_query_and_exception_text():
    msg = {"event": "$exception", "properties": {
        "$ip": "203.0.113.9",
        "$current_url": "https://x.example/reset?token=SECRET#frag",
        "$request_path": "/api/v1/auth/reset?token=SECRET",
        "$exception_values": ["bad input alice@example.com"],
        "$exception_list": [{"type": "ValueError", "value": "bad input alice@example.com"}],
        "kept": 1,
    }}
    props = scrub_event(msg)["properties"]
    assert "$ip" not in props and "$exception_values" not in props
    assert props["$current_url"] == "https://x.example/reset"
    assert props["$request_path"] == "/api/v1/auth/reset"
    assert props["$exception_list"][0] == {"type": "ValueError", "value": ""}
    assert props["kept"] == 1


def test_scrub_event_tolerates_odd_shapes():
    assert scrub_event({"event": "x"}) == {"event": "x"}
    assert scrub_event({"properties": {"$exception_list": None}})["properties"]["$exception_list"] is None


def test_purge_user_deletes_mail_deliveries_for_the_address():
    conn = MagicMock()
    conn.execute.return_value.fetchall.return_value = []
    with patch.object(admin_purge, "_tables_with_column", return_value=[]):
        admin_purge.purge_user(conn, "u1", "Alice@Example.com")
    sqls = [c.args[0] for c in conn.execute.call_args_list]
    hit = [c for c in conn.execute.call_args_list if "mail_deliveries" in c.args[0]]
    assert hit and hit[0].args[1] == ("Alice@Example.com",)
    assert sqls.index(hit[0].args[0]) < sqls.index("DELETE FROM users WHERE id = ?")

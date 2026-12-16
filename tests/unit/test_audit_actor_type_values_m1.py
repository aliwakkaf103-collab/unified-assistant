"""audit_events.actor_type has a PostgreSQL CHECK ('user','agent','system'); SQLite does not.
op 12 shipped actor_type="device" and 500'd only on Postgres. Guard every literal."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = {"user", "agent", "system"}


def test_every_literal_audit_actor_type_is_allowed():
    bad = []
    for f in (ROOT / "apps").rglob("*.py"):
        for m in re.finditer(r'actor_type\s*=\s*"([^"]+)"', f.read_text()):
            if m.group(1) not in ALLOWED:
                bad.append((str(f.relative_to(ROOT)), m.group(1)))
    assert not bad, bad

from __future__ import annotations

import importlib.util
import os
import re
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain"):
    if str(ROOT / pkg) not in sys.path:
        sys.path.insert(0, str(ROOT / pkg))

from app.db import SQLITE_DDL  # noqa: E402
from domain import AccessTier, DEFAULT_ACCESS_TIER  # noqa: E402


def _load():
    spec = importlib.util.spec_from_file_location("m0022", ROOT / "migrations/versions/0022_access_tier.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestAccessTier(unittest.TestCase):
    def test_enum_and_default_is_lowest(self):
        self.assertEqual({t.value for t in AccessTier}, {"super_admin", "subscriber", "chat_user"})
        self.assertIs(DEFAULT_ACCESS_TIER, AccessTier.CHAT_USER)

    def test_sqlite_new_account_defaults_to_chat_user(self):
        c = sqlite3.connect(":memory:")
        c.executescript(SQLITE_DDL)
        c.execute(
            "INSERT INTO users (id,email,display_name,password_hash,created_at,updated_at) VALUES ('u','a@b.c','A','x','n','n')"
        )
        self.assertEqual(c.execute("SELECT access_tier FROM users").fetchone()[0], "chat_user")

    def test_revision_chain_and_single_head(self):
        m = _load()
        self.assertEqual(m.down_revision, "0021_pg_index_gaps")
        revs, downs = set(), set()
        for f in (ROOT / "migrations/versions").glob("*.py"):
            t = f.read_text()
            revs.add(re.search(r'^revision = "([^"]+)"', t, re.M).group(1))
            d = re.search(r'^down_revision = "([^"]+)"', t, re.M)
            if d:
                downs.add(d.group(1))
        self.assertEqual(revs - downs, {"0054_user_briefs"})  # single head after user briefs

    def test_migration_promotes_only_allowlisted_owner(self):
        m = _load()
        bind = MagicMock()
        with patch.dict(os.environ, {"A30_LOCKDOWN_ALLOWED_EMAILS": " Owner@X.com "}), \
             patch.object(m.op, "execute") as ex, patch.object(m.op, "get_bind", return_value=bind):
            m.upgrade()
        sql = " ".join(str(c.args[0]) for c in ex.call_args_list)
        self.assertIn("DEFAULT 'chat_user'", sql)
        self.assertEqual(bind.execute.call_count, 1)
        self.assertEqual(bind.execute.call_args.args[1], {"e": "owner@x.com"})
        self.assertNotIn("tenant_memberships", Path(m.__file__).read_text().split('"""')[2])


if __name__ == "__main__":
    unittest.main()

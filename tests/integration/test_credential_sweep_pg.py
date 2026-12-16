"""Credential sweep on real PostgreSQL as the restricted app role (RLS tables swept per tenant)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live PostgreSQL credential sweep test")
class TestCredentialSweepPg(unittest.TestCase):
    def test_sweep_deletes_only_long_expired_rows_in_every_tenant(self) -> None:
        import psycopg
        from psycopg.rows import dict_row
        from app.services.credential_sweep import sweep_expired_credentials

        tenants = [str(uuid4()), str(uuid4())]
        users = [str(uuid4()), str(uuid4())]
        marker = uuid4().hex[:8]
        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as a:
            for t, u in zip(tenants, users):
                a.execute("INSERT INTO tenants (id, slug, name) VALUES (%s,%s,'T')", (t, f"cs-{t[:8]}"))
                a.execute("INSERT INTO users (id,email,display_name,password_hash) VALUES (%s,%s,'U','h')", (u, f"cs-{u[:8]}@test.local"))
                for label, days in (("old", -40), ("recent", -2), ("future", 5)):
                    a.execute(
                        "INSERT INTO refresh_tokens (id,tenant_id,user_id,token_hash,family_id,expires_at) VALUES (%s,%s,%s,%s,%s, now() + make_interval(days => %s))",
                        (str(uuid4()), t, u, f"{marker}-{label}-{uuid4()}", str(uuid4()), days),
                    )
                    a.execute(
                        "INSERT INTO idempotency_records (id,tenant_id,idempotency_key,method,path,request_hash,response_status,response_body,expires_at) VALUES (%s,%s,%s,'POST','/x','r',200,'{}', now() + make_interval(days => %s))",
                        (str(uuid4()), t, f"{marker}-{label}-{uuid4()}", days),
                    )
                    a.execute(
                        "INSERT INTO oauth_states (id,tenant_id,user_id,provider,state_hash,code_verifier_enc,nonce,redirect_uri,scopes,expires_at) VALUES (%s,%s,%s,'google',%s,'v','n','http://x','[]', now() + make_interval(days => %s))",
                        (str(uuid4()), t, u, f"{marker}-{label}-{uuid4()}", days),
                    )
            for label, days in (("old", -40), ("recent", -2)):
                a.execute("INSERT INTO email_login_codes (id,email,code_hash,expires_at,created_at) VALUES (%s,%s,'h', now() + make_interval(days => %s), now())", (str(uuid4()), f"{marker}-{label}@x.test", days))
                a.execute("INSERT INTO password_reset_tokens (id,user_id,token_hash,expires_at,created_at) VALUES (%s,%s,%s, now() + make_interval(days => %s), now())", (str(uuid4()), users[0], f"{marker}-{label}", days))
            a.commit()

        report = sweep_expired_credentials(dry_run=False)
        self.assertGreaterEqual(report["total"], 2 * 3 + 2)

        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as a:
            def left(sql: str, col: str) -> set[str]:
                return {r[col].split("-")[1] if col != "email" else r[col].split("@")[0].split("-")[1]
                        for r in a.execute(sql, (f"{marker}%",)).fetchall()}
            self.assertEqual(left("SELECT token_hash AS c FROM refresh_tokens WHERE token_hash LIKE %s", "c"), {"recent", "future"})
            self.assertEqual(left("SELECT idempotency_key AS c FROM idempotency_records WHERE idempotency_key LIKE %s", "c"), {"recent", "future"})
            self.assertEqual(left("SELECT state_hash AS c FROM oauth_states WHERE state_hash LIKE %s", "c"), {"recent", "future"})
            self.assertEqual(left("SELECT token_hash AS c FROM password_reset_tokens WHERE token_hash LIKE %s", "c"), {"recent"})
            self.assertEqual(left("SELECT email FROM email_login_codes WHERE email LIKE %s", "email"), {"recent"})
            n = a.execute("SELECT count(*) n FROM refresh_tokens WHERE token_hash LIKE %s", (f"{marker}%",)).fetchone()["n"]
            self.assertEqual(n, 4, "both tenants swept, 2 kept each")


if __name__ == "__main__":
    unittest.main()

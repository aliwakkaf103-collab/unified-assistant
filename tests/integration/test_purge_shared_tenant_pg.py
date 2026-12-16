"""purge_user on real PostgreSQL: a member of a SHARED tenant must be erasable.

Found 2026-12-04 (b7/data-safety): 12 columns reference users(id) outside user_id/owner_id/created_by
(task_comments.author_id, plan_gates.requested_by, skill_runs.triggered_by, memory_items.owner_user_id,
approver/reviewer columns...). purge_user deleted only the first three, so deleting a user who had
touched a shared tenant failed at DELETE FROM users and the admin route fell back to "disable".
"""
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


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live PostgreSQL purge test")
class TestPurgeSharedTenantPg(unittest.TestCase):
    def test_member_of_shared_tenant_is_fully_erased_and_others_keep_data(self) -> None:
        import psycopg
        from psycopg.rows import dict_row
        from app.db import db_session
        from app.services.admin_purge import purge_user

        shared, solo = str(uuid4()), str(uuid4())
        u1, u2 = str(uuid4()), str(uuid4())
        email1 = f"gone-{u1[:8]}@test.local"
        proj, task, skill, plan = (str(uuid4()) for _ in range(4))
        c_gone, c_keep = str(uuid4()), str(uuid4())
        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as a:
            a.execute("INSERT INTO tenants (id, slug, name) VALUES (%s,%s,'Shared'),(%s,%s,'Solo')",
                      (shared, f"sh-{shared[:8]}", solo, f"so-{solo[:8]}"))
            a.execute("INSERT INTO users (id,email,display_name,password_hash) VALUES (%s,%s,'U1','h'),(%s,%s,'U2','h')",
                      (u1, email1, u2, f"keep-{u2[:8]}@test.local"))
            a.execute("INSERT INTO tenant_memberships (id,tenant_id,user_id,role,status,created_at) VALUES "
                      "(%s,%s,%s,'member','active',now()),(%s,%s,%s,'owner','active',now()),(%s,%s,%s,'owner','active',now())",
                      (str(uuid4()), shared, u1, str(uuid4()), shared, u2, str(uuid4()), solo, u1))
            a.execute("INSERT INTO projects (id,tenant_id,owner_id,key,name) VALUES (%s,%s,%s,'K','P')", (proj, shared, u2))
            a.execute("INSERT INTO tasks (id,tenant_id,project_id,created_by,title) VALUES (%s,%s,%s,%s,'T')", (task, shared, proj, u2))
            a.execute("INSERT INTO skills (id,tenant_id,name,checksum,created_by,owner_user_id,approved_by) VALUES (%s,%s,'S','c',%s,%s,%s)",
                      (skill, shared, u2, u1, u1))
            a.execute("INSERT INTO skill_runs (tenant_id,skill_id,version,triggered_by,status) VALUES (%s,%s,'1',%s,'completed')", (shared, skill, u1))
            a.execute("INSERT INTO plan_gates (id,tenant_id,parent_task_id,requested_by,created_at,updated_at) VALUES (%s,%s,%s,%s,now(),now())",
                      (plan, shared, task, u1))
            a.execute("INSERT INTO task_comments (id,tenant_id,task_id,author_id,body,created_at) VALUES (%s,%s,%s,%s,'bye',now()),(%s,%s,%s,%s,'stay',now())",
                      (c_gone, shared, task, u1, c_keep, shared, task, u2))
            a.execute("INSERT INTO memory_items (tenant_id,subject,memory_type,content,source,owner_user_id,reviewed_by) VALUES "
                      "(%s,'mine','semantic','x','t',%s,%s),(%s,'theirs','semantic','y','t',%s,NULL)", (shared, u1, u1, shared, u2))
            a.execute("INSERT INTO audit_events (tenant_id,actor_type,actor_id,action,resource_type,outcome) VALUES (%s,'user',%s,'x.y','thing','success')", (solo, u1))
            a.commit()

        with db_session(TEST_PG_URL) as conn:
            purge_user(conn, u1, email1)

        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as a:
            def n(sql, *p):
                return a.execute(sql, p).fetchone()["n"]
            self.assertEqual(n("SELECT count(*) n FROM users WHERE id=%s", u1), 0)
            self.assertEqual(n("SELECT count(*) n FROM users WHERE id=%s", u2), 1)
            # solo tenant has immutable audit history: data purged, tenant row kept as a tombstone
            tomb = a.execute("SELECT name, status FROM tenants WHERE id=%s", (solo,)).fetchone()
            self.assertEqual(tomb["status"], "deleted")
            self.assertTrue(tomb["name"].startswith("deleted-"))
            self.assertEqual(n("SELECT count(*) n FROM tenant_memberships WHERE tenant_id=%s", solo), 0)
            self.assertEqual(n("SELECT count(*) n FROM audit_events WHERE tenant_id=%s", solo), 1)
            self.assertEqual(n("SELECT count(*) n FROM tenants WHERE id=%s", shared), 1)
            self.assertEqual(n("SELECT count(*) n FROM tenant_memberships WHERE user_id=%s", u1), 0)
            self.assertEqual(n("SELECT count(*) n FROM task_comments WHERE id=%s", c_gone), 0)
            self.assertEqual(n("SELECT count(*) n FROM task_comments WHERE id=%s", c_keep), 1)
            self.assertEqual(n("SELECT count(*) n FROM plan_gates WHERE id=%s", plan), 0)
            self.assertEqual(n("SELECT count(*) n FROM skill_runs WHERE triggered_by=%s", u1), 0)
            self.assertEqual(n("SELECT count(*) n FROM memory_items WHERE subject='mine' AND tenant_id=%s", shared), 0)
            self.assertEqual(n("SELECT count(*) n FROM memory_items WHERE subject='theirs' AND tenant_id=%s", shared), 1)
            sk = a.execute("SELECT owner_user_id, approved_by FROM skills WHERE id=%s", (skill,)).fetchone()
            self.assertIsNone(sk["owner_user_id"])
            self.assertIsNone(sk["approved_by"])

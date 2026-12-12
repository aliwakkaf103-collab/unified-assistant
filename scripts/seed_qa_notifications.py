#!/usr/bin/env python3
"""QA helper: seed (or remove) sample notifications for one account.

Lets a reviewer see notification rows (mixed English/Arabic text, a Gmail
token notice that the UI localizes, read and unread) on a deployed build.
Rows are tagged payload.qa_seed so --remove deletes exactly what this script
added. Needs DATABASE_URL, like the other maintenance scripts.

    python scripts/seed_qa_notifications.py --email you@example.com
    python scripts/seed_qa_notifications.py --email you@example.com --remove
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

SAMPLES = [
    # (type, title, body, payload, read)
    ("gmail_token_maintenance", "Gmail connection expiring soon",
     "Your Google consent for Gmail expires in ~2 day(s). Reconnect Google from the integrations page.",
     {"kind": "expiry_warning"}, False),
    ("task", "✅ خلصت: ملخص اجتماع الأسبوع", "تم إعداد الملخص بنجاح. شوف النتيجة بالمحادثة.", {}, False),
    ("system", "Backup finished", "Nightly backup completed (12 files). See the audit log.", {}, True),
]


def seed(email: str, *, remove: bool = False, db_url: str | None = None) -> int:
    from app.db import db_session
    from app.helpers import utc_now

    with db_session(db_url) as conn:
        user = conn.execute("SELECT id FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
        if not user:
            raise SystemExit(f"no user with email {email}")
        member = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ? LIMIT 1", (user["id"],)).fetchone()
        if not member:
            raise SystemExit("user has no tenant membership")
        user_id, tenant_id = str(user["id"]), str(member["tenant_id"])

    with db_session(db_url, tenant_id=tenant_id) as conn:
        if remove:
            rows = conn.execute(
                "SELECT id FROM notifications WHERE user_id = ? AND CAST(payload AS TEXT) LIKE ?",
                (user_id, '%"qa_seed": true%'),
            ).fetchall()
            for r in rows:
                conn.execute("DELETE FROM notifications WHERE id = ?", (r["id"],))
            return len(rows)
        now = utc_now()
        for ntype, title, body, payload, read in SAMPLES:
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid4()), tenant_id, user_id, ntype, title, body,
                 json.dumps({**payload, "qa_seed": True}), now if read else None, now),
            )
        return len(SAMPLES)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--email", required=True)
    ap.add_argument("--remove", action="store_true", help="delete the notifications this script seeded")
    args = ap.parse_args()
    n = seed(args.email, remove=args.remove)
    print(json.dumps({"removed" if args.remove else "seeded": n}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

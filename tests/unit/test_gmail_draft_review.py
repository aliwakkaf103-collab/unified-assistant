"""Rehearse durable review receipts with the product's SQLite schema."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import sqlite3
from pathlib import Path
import sys
from threading import Barrier
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
for relative in ('apps/api', 'packages/domain', 'packages/contracts', 'packages/policies', 'packages/providers'):
    sys.path.insert(0, str(ROOT / relative))

from app.db import SQLITE_DDL as APP_SCHEMA  # noqa: E402
from app.gmail_draft_journey import Binding, Outcome, Preview, Receipt, Route, validated_draft  # noqa: E402
from app.gmail_draft_review import (  # noqa: E402
    SQLITE_DDL, ReviewStatus, claim_review, finish_with_receipt, open_review, review_status,
)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "reviews.sqlite3"
    with _connect(path) as conn:
        conn.executescript(APP_SCHEMA)
        conn.executescript(SQLITE_DDL)
        conn.execute("INSERT INTO tenants (id, slug, name, status, created_at, updated_at) VALUES ('t','test','Test','active','now','now')")
        conn.execute("INSERT INTO users (id, email, display_name, password_hash, created_at, updated_at) VALUES ('u','user@example.invalid','User','fixture','now','now')")
        conn.execute("INSERT INTO tenant_memberships (id, tenant_id, user_id, role, created_at) VALUES ('m','t','u','owner','now')")
        conn.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name, created_at, updated_at) VALUES ('p','t','u','test','Test','now','now')")
        conn.execute("INSERT INTO conversations (id, tenant_id, project_id, created_by, created_at, updated_at) VALUES ('c','t','p','u','now','now')")
    return path


def _connect(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _preview():
    return Preview(str(uuid4()), Binding("t","u","c","private-telegram-1","test-mailbox-1"),
                   validated_draft("target@example.invalid", "موضوع خاص للتجربة", "نص تجريبي ما بينحفظ بالسجل"),
                   Route.BROWSER, "test@example.invalid", 100, True)


def _review_args(p):
    return dict(reviewed_id=p.id, reviewed_digest=p.digest, now=50, direct_explicit_confirmation=True)


def _receipt(p, outcome):
    return Receipt(p.id, p.digest, p.binding, p.route, p.synthetic, outcome, "draft-1" if outcome is Outcome.VERIFIED else "")


def test_exact_one_claim_stays_consumed_after_restart(db):
    p = _preview()
    with _connect(db) as conn:
        assert open_review(conn,p,request_id="turn-1",now=10)
        assert review_status(conn,p,p.binding,now=10) is ReviewStatus.PENDING
        assert not open_review(conn,replace(p,id=str(uuid4()),route=Route.CONNECTOR),request_id="turn-1",now=10)
        values = "|".join(str(x) for x in conn.execute("SELECT * FROM gmail_draft_reviews").fetchone())
        for field in (p.draft.subject, p.draft.body, p.draft.recipient, p.account_address, p.binding.account_id, p.binding.context_id):
            assert field not in values
    with _connect(db) as conn:
        claim = claim_review(conn,p,p.binding,**_review_args(p))
        assert claim is not None
    with _connect(db) as conn:
        assert review_status(conn,p,p.binding,now=60) is ReviewStatus.UNVERIFIED
        assert not claim_review(conn,p,p.binding,**_review_args(p))
        assert not finish_with_receipt(conn,claim,replace(_receipt(p,Outcome.VERIFIED),route=Route.CONNECTOR))
        assert finish_with_receipt(conn,claim,_receipt(p,Outcome.VERIFIED))
        assert not finish_with_receipt(conn,claim,_receipt(p,Outcome.UNKNOWN))
        assert review_status(conn,p,p.binding,now=120) is ReviewStatus.VERIFIED


@pytest.mark.parametrize('field',list(vars(_preview().binding)))
def test_binding_denies_changed_identity(db, field):
    p = _preview()
    with _connect(db) as conn:
        assert open_review(conn,p,request_id="turn-2",now=10)
        other = replace(p.binding, **{field:"wrong"})
        assert review_status(conn,p,other,now=10) is ReviewStatus.BLOCKED
        assert not claim_review(conn,p,other,**_review_args(p))
        assert review_status(conn,p,p.binding,now=10) is ReviewStatus.PENDING


@pytest.mark.parametrize('sql', ["UPDATE projects SET status='deleted'", "UPDATE tenant_memberships SET status='revoked'",
                                 "UPDATE conversations SET deleted_at='now'", "UPDATE users SET status='revoked'",
                                 "UPDATE tenants SET status='inactive'"])
def test_claim_rechecks_current_active_scope(db, sql):
    p = _preview()
    with _connect(db) as conn:
        assert open_review(conn,p,request_id="turn-3",now=10)
        conn.execute(sql)
        assert not claim_review(conn,p,p.binding,**_review_args(p))
        assert not open_review(conn,replace(p,id=str(uuid4())),request_id="turn-4",now=10)


def test_expiry_generic_confirmation_and_content_changes(db):
    p = _preview()
    args = _review_args(p)
    with _connect(db) as conn:
        assert not open_review(conn,replace(p,expires_at=9999),request_id="turn-5",now=10)
        assert open_review(conn,p,request_id="turn-5",now=10)
        assert not claim_review(conn,p,p.binding,**(args | {'now':100}))
        assert not claim_review(conn,p,p.binding,**(args | {'direct_explicit_confirmation':False}))
        assert not claim_review(conn,replace(p,draft=replace(p.draft,body='غيرت النص')),p.binding,**args)
        assert review_status(conn,p,p.binding,now=100) is ReviewStatus.BLOCKED


def test_race_allows_one_worker(db):
    p = _preview()
    with _connect(db) as conn:
        assert open_review(conn,p,request_id="turn-6",now=10)
    gate = Barrier(2)

    def attempt(_):
        with _connect(db) as conn:
            gate.wait(timeout=5)
            return claim_review(conn,p,p.binding,**_review_args(p))

    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b = pool.map(attempt,range(2))
    assert (a is not None) != (b is not None)
    with _connect(db) as conn:
        assert review_status(conn,p,p.binding,now=60) is ReviewStatus.UNVERIFIED
        assert finish_with_receipt(conn,a or b,_receipt(p,Outcome.UNKNOWN))
        assert not claim_review(conn,p,p.binding,**_review_args(p))
        assert review_status(conn,p,p.binding,now=60) is ReviewStatus.UNVERIFIED

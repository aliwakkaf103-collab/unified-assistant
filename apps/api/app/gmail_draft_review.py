"""Default-inert draft review journal. It never calls a connector or browser.

Pass authenticated identities and reconstruct the exact server-side proposal
before calling. Commit a successful claim before any external write. A crash
or an ambiguous result leaves the review consumed; reconcile instead of retrying.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from app.gmail_draft_journey import Binding, Outcome, Preview, Receipt, matches_review

MAX_REVIEW_SECONDS = 600

# Tested against the same SQLite schema used by the app. Migration 0055 uses
# equivalent columns with Postgres UUID types and forced tenant isolation.
SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS gmail_draft_reviews (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    actor_id TEXT NOT NULL REFERENCES users(id),
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    request_id TEXT NOT NULL,
    digest TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending','started','unknown','verified','not_started')),
    claim_id TEXT,
    UNIQUE (tenant_id, actor_id, conversation_id, request_id)
);
"""

# Text, mailbox identity and route are bound by the proposal digest, not stored
# in this journal. The caller must separately retain the reviewed values safely.
# Scope is checked at the time of the same SQL statement as insert or claim.


def _scope(b: Binding) -> tuple[str, str, str]:
    return b.conversation_id, b.tenant_id, b.actor_id


def _lookup(proposal: Preview) -> tuple:
    b = proposal.binding
    return proposal.id, b.tenant_id, b.actor_id, b.conversation_id, proposal.digest


def open_review(conn, proposal: Preview, *, request_id: str, now: int) -> bool:
    """Reserve this authenticated request's one review. No plain draft text is written."""
    if not request_id or len(request_id) > 128 or proposal.expires_at - now > MAX_REVIEW_SECONDS:
        return False
    if not matches_review(proposal, proposal.binding, reviewed_id=proposal.id, reviewed_digest=proposal.digest,
                          now=now, direct_explicit_confirmation=True):
        return False
    b = proposal.binding
    sql = """
        INSERT INTO gmail_draft_reviews (id, tenant_id, actor_id, conversation_id, request_id, digest, expires_at, state)
        SELECT ?, ?, ?, ?, ?, ?, ?, 'pending'
        WHERE EXISTS (
    SELECT 1 FROM conversations AS c
    JOIN projects AS p ON p.id = c.project_id AND p.tenant_id = c.tenant_id
    JOIN tenant_memberships AS m ON m.tenant_id = c.tenant_id AND m.user_id = c.created_by
    JOIN users AS u ON u.id = c.created_by
    JOIN tenants AS t ON t.id = c.tenant_id
    WHERE c.id = ? AND c.tenant_id = ? AND c.created_by = ? AND p.owner_id = c.created_by
      AND c.deleted_at IS NULL AND p.status = 'active' AND m.status = 'active'
      AND u.status = 'active' AND t.status = 'active'
) ON CONFLICT DO NOTHING
    """
    result = conn.execute(sql, (proposal.id, b.tenant_id, b.actor_id, b.conversation_id, request_id,
                                proposal.digest, proposal.expires_at, *_scope(b)))
    return result.rowcount == 1


class ReviewStatus(str, Enum):
    BLOCKED = "blocked"
    PENDING = "pending"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    NOT_STARTED = "not_started"


@dataclass(frozen=True)
class ClaimedReview:
    proposal: Preview
    claim_id: str


def review_status(conn, proposal: Preview, binding: Binding, *, now: int) -> ReviewStatus:
    if binding != proposal.binding:
        return ReviewStatus.BLOCKED
    sql = """
        SELECT state, expires_at FROM gmail_draft_reviews
        WHERE id = ? AND tenant_id = ? AND actor_id = ? AND conversation_id = ? AND digest = ?
        AND EXISTS (
    SELECT 1 FROM conversations AS c
    JOIN projects AS p ON p.id = c.project_id AND p.tenant_id = c.tenant_id
    JOIN tenant_memberships AS m ON m.tenant_id = c.tenant_id AND m.user_id = c.created_by
    JOIN users AS u ON u.id = c.created_by
    JOIN tenants AS t ON t.id = c.tenant_id
    WHERE c.id = ? AND c.tenant_id = ? AND c.created_by = ? AND p.owner_id = c.created_by
      AND c.deleted_at IS NULL AND p.status = 'active' AND m.status = 'active'
      AND u.status = 'active' AND t.status = 'active'
)
    """
    row = conn.execute(sql, (*_lookup(proposal), *_scope(binding))).fetchone()
    if row is None:
        return ReviewStatus.BLOCKED
    state = row["state"]
    if state == "pending":
        return ReviewStatus.PENDING if now < row["expires_at"] else ReviewStatus.BLOCKED
    if state in ("started", "unknown"):
        return ReviewStatus.UNVERIFIED
    return ReviewStatus(state)


def claim_review(conn, proposal: Preview, binding: Binding, *, reviewed_id: str, reviewed_digest: str,
                 now: int, direct_explicit_confirmation: bool) -> ClaimedReview | None:
    """Atomically claim only the exact unexpired review. Commit before side effects."""
    if not matches_review(proposal, binding, reviewed_id=reviewed_id, reviewed_digest=reviewed_digest,
                          now=now, direct_explicit_confirmation=direct_explicit_confirmation):
        return None
    claim_id = str(uuid4())
    sql = """
        UPDATE gmail_draft_reviews SET state = 'started', claim_id = ?
        WHERE id = ? AND tenant_id = ? AND actor_id = ? AND conversation_id = ? AND digest = ?
          AND expires_at > ? AND state = 'pending'
        AND EXISTS (
    SELECT 1 FROM conversations AS c
    JOIN projects AS p ON p.id = c.project_id AND p.tenant_id = c.tenant_id
    JOIN tenant_memberships AS m ON m.tenant_id = c.tenant_id AND m.user_id = c.created_by
    JOIN users AS u ON u.id = c.created_by
    JOIN tenants AS t ON t.id = c.tenant_id
    WHERE c.id = ? AND c.tenant_id = ? AND c.created_by = ? AND p.owner_id = c.created_by
      AND c.deleted_at IS NULL AND p.status = 'active' AND m.status = 'active'
      AND u.status = 'active' AND t.status = 'active'
)
    """
    row = conn.execute(sql, (claim_id, *_lookup(proposal), now, *_scope(binding)))
    return ClaimedReview(proposal, claim_id) if row.rowcount == 1 else None


def finish_with_receipt(conn, claim: ClaimedReview, receipt: Receipt) -> bool:
    """Record only a matching executor receipt; no mismatched route can complete it."""
    p = claim.proposal
    if (receipt.proposal_id != p.id or receipt.proposal_digest != p.digest or receipt.binding != p.binding
            or receipt.route is not p.route or receipt.synthetic != p.synthetic
            or receipt.outcome is Outcome.VERIFIED and not receipt.draft_id.strip()):
        return False
    row = conn.execute("""
        UPDATE gmail_draft_reviews SET state = ?
        WHERE id = ? AND tenant_id = ? AND actor_id = ? AND conversation_id = ? AND digest = ?
          AND claim_id = ? AND state = 'started'
        """, (receipt.outcome.value, *_lookup(p), claim.claim_id))
    return row.rowcount == 1

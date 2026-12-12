# ADR-0002 backfill check

Date: 2026-12-04, against main 17bdcd03. Verdict: a backfill is SAFE TO DEFER - current runtime behavior does not depend on the stored tier for the owner, so nothing is broken by its absence. Drafting the backfill migration before the owner's decision is premature: the ADR is still مقترح and two consequences are undecided.

## Current tier mechanics (verified in code)

- **Register**: `users.access_tier` defaults to `chat_user` (db.py users DDL, DEFAULT 'chat_user'; register path in main.py never sets it).
- **Session tier**: `_session_tier` (main.py ~1018) reads `users.access_tier` per request - "DB is the source of truth; the token claim is informational."
- **Owner works anyway**: `require_tier` (deps.py ~118-140) and every direct admin check (main.py 1509, 1608, 1646) fall back to `allowed_emails()` (env A30_LOCKDOWN_ALLOWED_EMAILS): if the stored tier is below the minimum but the user's email is allowlisted, the check passes with tier treated as super_admin. The deps.py comment says this explicitly: "ADR-0002 backfill is undecided, so an owner whose users.access_tier was never promoted must not be locked out."
- **The only writer** of access_tier in the request path is `set_access_tier` (tiers.py, S16), called today only from invite acceptance with the invite's tier; invites themselves store a tier via 0032. Verified: `InviteCreateRequest.access_tier` (contracts) is `Literal["chat_user", "subscriber"]` - an invite cannot mint a stored super_admin, so the allowlist is currently the ONLY path to super_admin — at runtime through the `require_tier` fallback, and at migration time through `0022_access_tier`, which promotes allowlisted emails when it runs. That makes the owner backfill the load-bearing piece of adopting ADR-0002.

## What a backfill would be (once decided)

One statement, run under the owner role:

    UPDATE users SET access_tier = 'super_admin'
    WHERE lower(email) IN (<the allowlisted owner emails>);

- Scope: only the allowlisted owner(s). Per ADR-0002 consequences, every other account needs the owner's explicit decision - no backfill for them.
- Effect: makes the DB consistent with runtime behavior; the allowlist fallback in require_tier becomes redundant but stays as a safety net.
- Risk: LOW for the owner row (their runtime tier is already super_admin via the fallback, so the write changes nothing observable). Not idempotent-sensitive; re-runnable.
- Reversal: set the rows back to 'chat_user'; the allowlist fallback immediately restores access.
- **Token version**: since 2026-12-04 set_access_tier bumps token_version on a tier REVOKE only (the owner, S08 default 3); grants keep sessions valid. The backfill inherits that behavior; a forced re-login after backfill is a separate decision (S08 design doc, open question 3).

## Blockers before writing the migration

1. The owner adopts ADR-0002 (currently مقترح; j08 test pins the word).
2. The owner answers the ADR's open questions (tenant model; self-upgrade vs owner-only).
3. The exact owner email list to backfill - the env var is runtime config, not readable from the repo; the lead confirms it out of band.

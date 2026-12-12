# Audit hash chain

Code: `apps/api/app/audit_chain.py`, `record_audit_event` in `apps/api/app/helpers.py`, route `GET /api/v1/audit/verify` (permission `audit:read`). Migration `0043_audit_hash_chain` (additive).

Every audit event now carries `chain_seq` (1, 2, 3 ... per tenant), `prev_hash`, `entry_hash` and `chain_ts`. `entry_hash` is sha256 over the tenant, sequence, previous hash, event id, actor, action, resource, outcome, ids, canonical metadata and `chain_ts`. The tenant's head (`audit_chain_heads`: last seq and hash) is updated in the same transaction, which also serialises concurrent writers per tenant. A rolled-back event does not advance the chain.

`verify` recomputes the chain and returns `ok`, `checked`, `head_seq`, `head_hash`, `first_break` (`seq` and `reason`) and `unchained_rows`. Reasons: `entry_modified`, `prev_hash_mismatch`, `missing_or_reordered_entry`, `tail_missing_or_head_mismatch`.

Limits:

- Events written before the migration have no chain columns and are not covered (`unchained_rows`).
- The hash is unkeyed. Someone who can rewrite the whole table and the head can forge a new chain. Copy `head_hash` somewhere else from time to time to pin it.
- `audit_events` stays append-only (UPDATE and DELETE are revoked and trigger-blocked); only the head table is mutable.

Tested: SQLite unit tests (`tests/unit/test_audit_hash_chain.py`: chaining, edit, metadata edit, delete, tail removal, rollback, endpoint) and a local PostgreSQL 16 run on 2026-12-06 (migration 0043 applied on top of 0001 to 0042, events written as the app role under RLS, JSONB and UUID round trip verified, a trigger-bypassing edit detected). NOT live-probed on production; the migration is not on prod yet.

# Performance and free-tier cost review (2026-12-04)

Branch `b7/perf`. Measured locally, not on production. Numbers marked "estimate" are not measured.

## N+1 and slow endpoints
Profiled 23 GET endpoints on a seeded DB with 5 and then 60 rows of each kind. Query count per request
is constant (1 to 4) between 5 and 60 rows, so no N+1. Latency is 4 to 8 ms on SQLite.
SQLite does not show Postgres plan problems, so this says nothing about index use at scale.

## Indexes (Postgres 16, migrated to 0037)
Every list endpoint has a `(tenant_id, <time> DESC)` style index. Two were exact duplicates of a UNIQUE
constraint index and are dropped by migration 0038:
- `idx_messages_tenant_conv_seq` (same as the messages unique key)
- `idx_idempotency_tenant_key` (same as the idempotency unique key)
Saves write cost and storage on every message and idempotent request. Downgrade recreates them.
Not done: EXPLAIN on realistic row counts (only small local data was used).

## Worker idle polling (the main cost lever)
The worker runs inside the API service. Each cycle makes per-tenant queries. Measured query count per
cycle (pending tasks + outbox + stale heartbeat), SQLite, with T tenants: T=1: 18, T=20: 113, T=100: 513.
So roughly 5 queries per tenant per cycle plus a few fixed. When idle it sleeps 5 s growing to 60 s.
Effect: while the Render API is awake, the DB is touched at least every 60 s, so Neon never reaches
its 5-minute scale-to-zero. Estimate: 0.25 CU x 24 h = 6 CU-h/day, about 180 CU-h/month if always awake,
against the 100 CU-h free cap (30-day month). Render Free sleeps after 15 min without traffic, which limits this, but
the daily 05:23 UTC uptime monitor and any traffic wake it. Compute size and real usage were not checked.
Option (not applied, owner/lead decision): raise WORKER_IDLE_MAX_SECONDS to 300+ so Neon can sleep between
bursts. Cost: queued tasks may wait up to that long when idle. Check Neon console "Usage" for real CU-hours first.

## Free-tier limits (sources)
- Neon Free: 100 CU-h per project per month, scale to zero after 5 min idle, 1 GB storage, 5 GB egress,
  6 h restore window. https://neon.com/faqs/free-plan-limits-and-quotas , https://neon.com/docs/introduction/plans
- Render Free web: sleeps after 15 min idle, about 1 min cold start, 750 instance hours per month,
  512 MB RAM, ephemeral disk. https://render.com/docs/free
- Render Free Postgres expires 30 days after creation (old DB, already suspended).

## Remaining items
1. Check Neon "Usage" for real CU-hours and storage before changing polling.
2. EXPLAIN ANALYZE on messages, memory search and audit lists with 100k+ rows.
3. Decide on WORKER_IDLE_MAX_SECONDS (above).
4. Cold start of about 1 min after sleep: the web app should show a "waking up" state (not checked here).

## EXPLAIN ANALYZE at scale (added)
Local PG16, 2 tenants (80/20), 150k messages, 150k tasks, 120k memory items, 50k documents, 150k chunks,
150k audit events (364 MB). Times are server execution time, warm cache, one tenant.

| Query | Before | After |
| --- | --- | --- |
| messages of one conversation, desc limit 30 | 0.2 ms (unique index) | same |
| tasks list (no filter, status, project filters) | 0.1 ms (idx_tasks_tenant_created) | same |
| documents list | 0.2 ms | same |
| audit list, with action filter | 0.1 ms | same |
| audit by resource (task timeline) | 27.6 ms parallel seq scan | 0.06 ms (idx_audit_tenant_resource) |
| memory search, no filter | 60 ms seq scan + sort | 0.06 ms (idx_memory_live_rank) |
| memory pinned load / auto-curation | 28 ms seq scan + sort | 0.3 ms (idx_memory_active_updated) |
| memory search, content LIKE with no match | 60 ms | 76 ms (scans the rank index; inherent to %x% LIKE) |
| conversation list | 2.2 ms seq scan of 4000 convs | not changed (fine at this size) |
| documents filename search | 31 ms | not changed |
| conversation search, messages LIKE | 126 ms parallel seq scan | not changed |

Not fixed, needs a design decision:
1. services/knowledge.py (retrieval) loads EVERY indexed chunk of the tenant, with embeddings, and every active memory,
   then scores them in Python. DB side it is 75 ms for 80k chunks, but Python parsing and cosine on 80k vectors costs
   far more and uses RAM (Render Free has 512 MB). Fix: use the existing pgvector HNSW and tsv indexes (ORDER BY
   embedding <=> q LIMIT n) and score only candidates. Not a small change.
2. LIKE '%x%' on messages and memory content cannot use a btree. pg_trgm GIN would fix it, but it needs the
   extension (check it is allowed on Neon free before relying on it). Linear cost: about 125 ms per 150k messages.
3. load_pinned (memory_pins.py) has no SQL LIMIT: it fetches every active row and filters in Python, but returns at most pin_limit() of them (default 10). It is fast now with the index, but the fetch still reads all active rows.
4. Tasks list with a rare status can scan far on idx_tasks_tenant_created; fine until tenants have 100k+ tasks.

## Retrieval memory and time, measured (services/knowledge.py)
Local PG16, 1536-d vectors (the production dimension), one tenant per size, chunks plus 10% as many memories.
Peak RSS of the process doing hybrid_knowledge_search + recall_memories (baseline 48 MB):

| Chunks | Before: time / peak RAM | After: time / peak RAM |
| --- | --- | --- |
| 1,000 | 0.47 s / 85 MB | same path (full scan below 2000 rows) |
| 10,000 | 4.5 s / 404 MB | 1.8 s / 90 MB |
| 50,000 | process killed (out of memory on a 2 GB box; about 2 GB extrapolated) | 2.1 s / 69 MB |

Cause: about 40 KB of RAM per 1536-d chunk (the vector arrives as text, then is parsed to a Python list).
Render Free has 512 MB, so the old path fails at roughly 10k chunks per tenant.
Fix: `_fetch_rows` scores only candidates when the tenant has more than KNOWLEDGE_FULL_SCAN_MAX (default 2000)
eligible rows: the KNOWLEDGE_ANN_CANDIDATES (default 200) nearest vectors from the pgvector HNSW index, plus up to 200
rows containing a query term. Scoring, thresholds and output are unchanged. At or below 2000 rows, on SQLite, or when the
query vector is not 1536-d, the original full scan runs, so small tenants get identical results. If the pgvector query
fails, it rolls back to a savepoint and falls back to the full scan.
Known differences for large tenants only: a row that matches by keyword but ranks outside the 200 newest keyword matches,
or a vector hit outside the 200 nearest, is no longer scored. HNSW with a tenant filter can return fewer than 200 rows
(post-filtering); the keyword candidates cover part of that gap.
Storage note (Neon Free, 1 GB): a 1536-d vector is about 6 KB, so 100k chunks is already about 600 MB before the HNSW index
(150 MB at 61k vectors locally).

# Personal knowledge flow — how the owner's knowledge fills the empty DB

Status: design, 2026-12-02. Grounded in code that already exists and is deployed; each mechanism below names its implementation. Goal: the AI copy stops answering generically and starts answering like someone who knows the owner.

## What already exists (verified in code)

- **Memory items with an approval gate.** `POST /api/v1/memory/items` creates a `candidate` item, embeds it (`gemini-embedding-001` via the Gemini key — free tier), blocks secrets (`contains_secret`), and flags conflicts (same subject + category, different content → `conflict_with_id`). `POST /api/v1/memory/items/{id}/approve` promotes to `active`. Search: `GET /api/v1/memory/search`. (apps/api/app/main.py:3823 search, :3870 create, :3989 approve)
- **Documents with chunk embeddings.** `POST /api/v1/documents` registers document metadata only (status `pending`); chunking and pgvector embeddings happen on upload — `POST /api/v1/documents/upload` calls `process_document_bytes` (`apps/worker/worker/documents.py`, run in the API process, not the worker).
- **Hybrid retrieval.** `GET /api/v1/knowledge/search` and the worker's `knowledge_search` tool combine semantic + keyword search across documents and memory (`apps/api/app/services/knowledge.py`). This is the tool the worker already calls on every task — it returned 0 matches in production only because the DB is empty.

So no new pipeline is needed. The flow is: put knowledge in through the two existing doors, approve it, and every future task retrieves it automatically.

## The flow

```
sources                    ingestion                      gate              retrieval
--------                   ----------                     ----              ---------
the owner chats with A30    ->   POST /memory/items        ->   candidate *    ->   knowledge_search
"teach A30" entries   ->   (subject, content,             (* clear facts may    in every task
His documents (PDF,        category, source)              auto-activate;
    notes, exports)   ->   POST /documents/upload      ->   see Rule 1)      + embeds
                           (API embeds + chunks)
```

Rules of the flow:
1. **Approval is the gate, per the owner's rule that important things need his OK — but the gate is now automatic, not manual.** Every creation path runs auto-curation (on by default): `POST /api/v1/memory/items`, chat extraction, and the `POST /api/v1/memory/auto-curate` batch endpoint. A clear, conflict-free, non-sensitive fact at or above the confidence floor is promoted to `active` immediately, without owner approval — per Ali's Dec 2, 2026 directive replacing the manual queue with automatic filtering. Only genuine conflicts, sensitive items, and low-confidence extractions stay in the owner's approval queue. The owner can still override any automatic decision through the approve/reject/delete endpoints.
2. **Provenance always.** Every item records `source` (e.g. `chat`, `seed-persona-v1`, `document:<id>`) so the My memory screen can show where each fact came from (decision U-009, U-026).
3. **Conflicts surface, never silently overwrite.** The existing conflict flag handles "the owner said X, later said Y".
4. **Secrets never enter memory.** `contains_secret` already blocks them at the API.
5. **Tenant isolation is enforced by `tenant_id` filters on every memory/knowledge query** — his knowledge never crosses accounts. (RLS also protects some tables, e.g. `refresh_tokens`; the `ai_app_user` role name itself was not found in code — review log archived in `../../../../../03_Archive/review-notes-ai-platform-docs-2026-12-06.md`.)

## Stage 2a — seed batch (proposed first fill)

Seed the persona facts from `../../../../AI_PERSONA.md` as memory items: identity, language, communication style, his seven rules, constraints (free tier, Syria). Method: call `POST /api/v1/memory/items` per fact with `source: "seed-persona-v1"`, then approve each — the seed list is shown to him first (a candidate list he approves in one pass). Note: seed items post with confidence 0.8–1.0, so with auto-curation on (the default) clear facts may go `active` before his pass; keep his gate by disabling auto-curation for the seed run or by reviewing the list before running it. Result: the very next task can retrieve "who the owner is" and answer in his style.

## Stage 2b — the teach loop

The natural ongoing source is conversation: when the owner tells A30 something worth keeping, A30 creates a candidate memory item and asks for a one-tap approve. This maps to the existing conversations + memory endpoints; server-side extraction already exists (the chat reply path extracts durable facts into candidates, source `chat-extraction`). The missing piece is the UI approve affordance — the My memory screen lists candidates but has no approve control. Keep it conservative: few, high-value candidates, never a stream of approval noise (decision U-012).

## Free-tier fit

- Embeddings: Gemini `gemini-embedding-001` (the default; `EMBEDDING_MODEL` can override) on the existing free key — no new cost, no new vendor.
- Storage: pgvector on the existing Postgres — no new service.
- Retrieval: hybrid SQL + vector search already deployed — no vector DB to pay for.

## What to build next (smallest useful steps, in order)

1. Seed script: reads an approved YAML/JSON list, posts memory items, prints candidate IDs for approval (runs anywhere with API access; no new infra).
2. One approval pass by the owner over the seed list (his gate).
3. Worker teach-loop: detect "remember this" intent in a conversation message, create candidate, surface for approval.
4. My memory screen wiring so the owner can inspect/edit/delete (inspect/edit/delete endpoints already exist; the approve endpoint exists too but the screen has no approve control yet).

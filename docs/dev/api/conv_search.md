# Conversation search (`conv_search.py`)

Source module: `apps/api/app/conv_search.py` (222 lines). All function names below
are from the code at base commit `9f75c92`; the file is byte-identical on current
main `8e3e5e4` (verified by fetching both). Platform root in the repo:
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`.

## What the module does

Ranked **text** search over conversation titles and message bodies. The module
docstring states the honest scope up front: this is **not** embedding search.
Matching is normalized text matching (case-folded, Arabic alef/ya/ta-marbuta
variants folded) over titles and message content, scored by how many query
terms a message contains. When plain matching finds fewer than 3 conversations,
one short model call may expand the query with related keywords (same language)
and the search is repeated with the extra terms weighted lower. Any model
failure silently keeps the plain results.

The module is pure search logic plus one optional expansion hook. It imports
only `iso_ts` from `app.helpers` (`helpers.py`, `iso_ts`).

Constants: `MAX_TERMS = 6`, `MIN_TERM_LEN = 2`, `SNIPPET_RADIUS = 60`,
`CANDIDATE_LIMIT = 300`.

## Functions

- `normalize(text)` — length-preserving fold so match offsets map back onto the
  original text: lowercases, then folds `أ`/`إ`/`آ`/`ٱ` to `ا`, `ى` to `ي`,
  `ة` to `ه` (table `_FOLD`).
- `sql_norm(column)` — the same folding expressed in SQL (`LOWER` plus
  `REPLACE` per pair, table `_SQL_FOLDS`); works on SQLite and PostgreSQL. The
  comment says to keep it in sync with `_FOLD`.
- `tokenize(query)` — strips tashkeel (`_TASHKEEL`), normalizes, splits on
  non-word characters (`_SPLIT`), drops terms shorter than `MIN_TERM_LEN`,
  de-duplicates, caps at `MAX_TERMS`.
- `escape_like(term)` — escapes `\`, `%`, `_` so user input cannot act as a
  `LIKE` wildcard.
- `find_marks(text, terms)` — all match spans (`[start, end]`) of the terms in
  the normalized text, sorted and merged where overlapping.
- `make_snippet(content, terms)` — a one-line snippet around the first match
  (`SNIPPET_RADIUS` characters before it, twice that after), with `…` prefix /
  suffix when trimmed, and the match marks shifted into snippet coordinates.
  With no match it returns the first `SNIPPET_RADIUS * 2` characters and no
  marks.
- `_fetch(conn, tenant_id, project_id, terms)` — two read queries, both tenant
  scoped and excluding soft-deleted conversations (`c.deleted_at IS NULL`),
  both capped at `CANDIDATE_LIMIT` and ordered by `created_at DESC`:
  1. messages joined to conversations, where the normalized message content
     matches any term (`LIKE`, escaped, `ESCAPE '\'`);
  2. conversations whose normalized title matches any term.
  An optional `project_id` adds `AND c.project_id = ?`. Every value is a bound
  parameter (fixed SQL fragments only).
- `_score(msgs, titles, terms, weight, acc)` — accumulates per-conversation
  scores into `acc`: each title term hit adds `weight * 5.0`; each message adds
  `weight * (hits + 1.5)` when it contains all terms, else `weight * hits`.
  Tracks the best-scoring message per conversation and `last_at` (the newest
  message `created_at`, via `iso_ts`).
- `search_conversations(conn, tenant_id, query, *, project_id=None, limit=20, expand=None)` —
  the orchestrator. `tokenize(query)`; no terms means
  `{"items": [], "mode": "text", "terms": []}`. Otherwise `_fetch` +
  `_score` at weight `1.0`. If fewer than 3 conversations matched and `expand`
  is given, it calls `expand(query)`, tokenizes the result, keeps up to
  `MAX_TERMS` new terms, re-fetches and re-scores them at weight `0.5`, and
  sets `mode` to `"text+ai"`; an exception from `expand` is swallowed and the
  plain results stand. Items are sorted by `(score, last_at)` descending and
  truncated to `limit`. Each item carries `conversation_id`, `title`,
  `project_id`, `snippet`, `marks`, `message_id`, `sequence_no`,
  `title_match`, and `score` (rounded to 2 decimals). The return value is
  `{"items": [...], "mode": "text" | "text+ai", "terms": [...]}`.
- `parse_expansion(text)` — parses the model's keyword list: if the text
  contains a `[...]` slice that parses as a JSON array, that list is used;
  otherwise the text is split on comma, newline, or Arabic comma (`،`). Capped
  at `MAX_TERMS`.
- `EXPAND_PROMPT` — bilingual (Arabic, then English) system prompt asking the
  model for up to 6 related keywords (synonyms or related words) in the
  query's language, as a JSON array only.

## Routes / entry points

One route, in `apps/api/app/main.py`:

- `GET /api/v1/conversations/search` — handler `search_conversations_endpoint`
  (`main.py`, line 2842). Query params: `q` (required, 1–200 characters),
  `project_id` (optional, must be a UUID), `limit` (default 20, 1–50),
  `ai` (default `true`). Guards: `require_chat_user_scope("chat")` and
  `require_perm("conversation:read")`. It opens a `db_session` for the
  caller's tenant, calls `search_conversations` with
  `expand=_expand_search_query if ai else None`, then calls `flush_usage`
  and returns the result.
- `_expand_search_query(query)` (`main.py`, line ~2829) — the `expand`
  callback: one short model call via `tracked_generate` with
  `task_type="conversation_search"`, `complexity="low"`,
  `remaining_budget_usd=1.0`, messages `[system: EXPAND_PROMPT, user:
  query[:200]]`; returns `parse_expansion(resp.content)`. It raises on
  provider failure; the caller (`search_conversations`) swallows that.

## What calls it

Only `apps/api/app/main.py`:

- `search_conversations_endpoint` calls `search_conversations`.
- `_expand_search_query` uses `EXPAND_PROMPT` and `parse_expansion`.
- `escape_like` is also imported by `main.py` as `_escape_like` (line 37)
  and reused in `search_memory` (`GET /api/v1/memory/search`, line 3850) to
  escape the user query in its `LIKE` filter. No other module imports from
  `conv_search`.

## What it reads and writes

Reads (read-only SQL in `_fetch`):

- `messages` — `id`, `conversation_id`, `sequence_no`, `content`,
  `created_at`, joined to `conversations` on `c.id = m.conversation_id` and
  matching `tenant_id`.
- `conversations` — `id`, `title`, `project_id`, `created_at`; only rows with
  `deleted_at IS NULL`.

Both queries are scoped to the caller's `tenant_id` (and optionally one
`project_id`).

Writes: none. `conv_search.py` contains no `INSERT`, `UPDATE`, or `DELETE`.
(The endpoint in `main.py` calls `flush_usage` after the search, but that
usage write belongs to `main.py`, not to this module.)

## Tests

`tests/unit/test_conversation_search_and_list.py` (183 lines, 12 test
methods) is the test file for this module. It imports `find_marks`,
`make_snippet`, `normalize`, `parse_expansion`, and `tokenize` directly from
`app.conv_search` and drives the route through `TestClient(app)` on a
temporary SQLite database:

- `TestPureHelpers` — `normalize`/`tokenize` Arabic folding and tashkeel
  stripping; `find_marks` offsets mapping back onto the original spelling;
  `make_snippet` ellipsis and shifted marks; `parse_expansion` from a JSON
  array and from a comma-separated Arabic list.
- `TestSearchApi` — list previews newest-first; content match with Arabic
  variants and marks (`test_content_match_with_arabic_variants_and_marks`);
  title match and ranking; tenant isolation (another tenant's conversation
  never appears); `LIKE` wildcards treated as literal (`%%` finds nothing,
  `100%` still matches); AI expansion finds related wording and a failing
  expansion falls back to plain `text` mode; no model call when plain
  results already reach 3 conversations; empty query rejected with 422.

No other test filename in the `tests/` tree (`unit`, `integration`, `load`,
`security`) mentions conversation search. The web chat-search tests
(`test_web_chat_search*.py`) exercise the web UI, not this module.

Note: the test suite was not run while writing this page; coverage above is
what the test file contains, as read from the repo.

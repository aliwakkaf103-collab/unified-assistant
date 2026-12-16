# contacts_tags — contact tags and tag/text search

Source module: `apps/api/app/contacts_tags.py` (100 lines).
Verified against current `main` head `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)"), fetched 2026-12-05. Task base was
`9f75c92`; main has since advanced — every claim below cites a function in the
module as fetched from current main.

## What it does

P20: per-user contact tags plus tag/text search, kept out of `main.py` on
purpose (module docstring). One tag set per contact, stored in the
`contact_tags` table; search matches a contact by name, email, phone, notes,
or tag text. Everything is scoped to the caller — contacts are per-user, and
another user's contact id is a 404 (`set_contact_tags`).

## Routes (entry points)

All three routes are registered by `register_contact_tags(app)`:

| Method | Path | Handler |
|---|---|---|
| `GET` | `/api/v1/contacts/search` | `search_contacts` |
| `GET` | `/api/v1/contacts/tags` | `list_contact_tags` |
| `PUT` | `/api/v1/contacts/{contact_id}/tags` | `set_contact_tags` |

## What calls it

`app.main` imports `register_contact_tags` (`apps/api/app/main.py:180`) and
calls `register_contact_tags(app)` during app setup (`main.py:5193`). No other
caller was found in the files fetched; the handlers are reached only through
these HTTP routes. All three handlers take
`ctx: TenantContext = Depends(get_current_context)`, so unauthenticated calls
are rejected (401) before any handler logic runs.

## What it reads and writes

Tables: `contacts` (read) and `contact_tags` (read and write).
`contact_tags` is defined by migration `0027_contact_tags`
(`migrations/versions/0027_contact_tags.py`): columns `contact_id`,
`user_id`, `tag`, `created_at`; primary key `(contact_id, tag)`; index
`idx_contact_tags_user_tag` on `(user_id, tag)`; row-level-security policy
`user_isolation` on `user_id`.

- `search_contacts` — reads `contacts` (filtered `c.user_id = ?`) and
  `contact_tags` via `_tags_for`, which selects `contact_id, tag` for the
  returned contact ids, ordered by tag. `q` (max 100 chars) matches
  `lower(name)`, `lower(email)`, `lower(phone)`, `lower(notes)`, or tag text,
  using `like_pattern` (`app.tag_utils.like_pattern`) with `LIKE ... ESCAPE '\'`
  so `%` and `_` in the query are literal. `tag` (max 100 chars) is an exact
  match via an `EXISTS` subquery on `contact_tags`, after
  `normalize_tag` (`app.tag_utils.normalize_tag`). `q` and `tag` combine with
  `AND`. `limit` defaults to 200, range 1–500. Results are ordered by
  `lower(name), id`; the response is `{"items": [...], "next_cursor": null}`,
  each item carrying its `tags` list. No writes.
- `list_contact_tags` — reads `contact_tags` joined to `contacts` on the
  caller's own rows only, `GROUP BY tag`, returning `{"items": [{"tag",
  "count"}]}` ordered by count descending, then tag. No writes.
- `set_contact_tags` — replaces a contact's whole tag set. It validates the
  id with `require_uuid` (`app.helpers.require_uuid`, 400 on a non-UUID),
  normalizes the body with `normalize_tags`
  (`app.tag_utils.normalize_tags`: tags are trimmed, inner whitespace
  collapsed, case-folded, de-duplicated, at most 10 tags of at most 32
  characters; banned characters `, ; " ' \ < > % _` and control characters
  raise 400 `VALIDATION_ERROR`). It then checks the contact exists and belongs
  to the caller (`SELECT id FROM contacts WHERE id = ? AND user_id = ?`),
  raising `ApiError(404, "NOT_FOUND", ...)` otherwise; deletes all of the
  contact's rows in `contact_tags`; and inserts one row per tag with
  `created_at` from `utc_now` (`app.db.utc_now`). An empty tag list clears all
  tags. The response is `{"id": contact_id, "tags": sorted(tags)}`. There is
  no `UPDATE` on `contact_tags` — replace is delete-then-insert. The request
  body is `ContactTagsBody` (`tags: list[str]`, at most 50 items by the
  Pydantic field limit; the tighter 10-tag limit comes from `normalize_tags`).

All responses go through `ok_response` (`app.envelope.ok_response`). Every
query binds `ctx.user_id`, and each handler calls
`conn.set_user_context(ctx.user_id)` on its `db_session` (`app.db.db_session`)
so the database-side RLS policy sees the same user.

## What it does not do

- No contact creation, update, or deletion — only tags on existing contacts.
  Creating a contact is a different route (`POST /api/v1/contacts`).
- No tag rename or merge operation; changing a tag means replacing the set
  via `set_contact_tags`.
- No pagination cursor: `search_contacts` always returns `next_cursor: null`
  and caps results at `limit`.

## Tests

Covering test file: `tests/unit/test_contact_tags_p20.py`. It builds the full
app (`app.main.app`) with a `TestClient` against a temporary SQLite database
(`app.db.init_db`) and covers, by test name:

- `TestNormalize.test_normalize_and_limits` — `normalize_tags` case-folding,
  de-duplication, whitespace collapsing, Arabic tag kept as-is, and rejection
  of blank, over-long, banned-character, and over-count tag sets.
- `TestContactTags.test_auth_required` — all three routes return 401 without
  a bearer token.
- `TestContactTags.test_tag_set_filter_search_and_listing` — set/replace tags,
  tag filter, text search across name/email/phone/notes/tag, `q` + `tag`
  combining with `AND`, literal `%`/`_` handling, tags returned per search
  item, tag list with counts, and clearing via an empty list.
- `TestContactTags.test_validation` — 400 `VALIDATION_ERROR` for bad tags,
  422 for a missing body, 400 for a non-UUID contact id, 400 for an over-long
  `tag` query, 422 for `limit=0`.
- `TestContactTags.test_isolation_between_users` — a second user gets 404 when
  tagging another user's contact, sees nothing by tag or text search, and
  sees none of the first user's tags in the tag list.
- `TestContactTags.test_existing_contact_routes_unchanged` — `GET
  /api/v1/contacts` still works with and without `q`.

`tests/unit/test_contacts_search_escape.py` does **not** cover this module: it
exercises `GET /api/v1/contacts?q=`, the contacts list route, not
`GET /api/v1/contacts/search`. The wildcard-literal behaviour of this
module's search is covered by `test_tag_set_filter_search_and_listing`
above instead.

The tests were read, not run, for this page; no test run is claimed here.

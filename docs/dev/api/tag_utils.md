# `tag_utils` — shared tag normalization

Source module: `apps/api/app/tag_utils.py` (40 lines). All paths are relative
to the platform root (`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`).
Claims below were checked against the source at current `main` HEAD
`8e3e5e4` (batch 12 base commit `9f75c92`); function names are the citations.

## What it does

`tag_utils` is a pure helper module — no routes, no database access, no I/O
of its own. Its module docstring says it is "Shared tag normalization for
contacts (P20) and documents (P22)". It gives both tag features one identical
definition of a valid tag and one identical way to build a search pattern, so
a tag written by the contacts endpoints and a tag written by the documents
endpoints are normalized the same way.

## Functions

### `normalize_tag(raw)` — one tag

Trims the input, collapses inner whitespace to single spaces, and
case-folds it (`" ".join(str(raw).split()).casefold()`). Raises
`ApiError(400, "VALIDATION_ERROR", ...)` — `ApiError` is defined in
`app/deps.py:23` — in three cases:

- the result is empty ("Tag must not be blank");
- it is longer than `MAX_TAG_LEN` = 32 characters ("Tag must be at most 32
  characters");
- it contains a banned character ("Tag contains an unsupported character").
  The banned set is the module-level regex `_BAD_CHARS`: control characters
  (`\x00`–`\x1f`, `\x7f`) plus `, ; " ' \ < > % _`. Note that `%` and `_` are
  banned here because they are `LIKE` wildcards — see `like_pattern` below.

### `normalize_tags(raw)` — a tag set

Normalizes each item with `normalize_tag`, drops duplicates while keeping
first-seen order, and raises `ApiError(400, "VALIDATION_ERROR", ...)` when
the deduplicated set has more than `MAX_TAGS` = 10 tags ("At most 10 tags
are allowed").

### `like_pattern(q)` — a search pattern

Returns a case-folded substring `LIKE` pattern for `q`: it strips and
case-folds the query, escapes backslash, `%`, and `_` (`\` → `\\`,
`%` → `\%`, `_` → `\_`), and wraps the result in `%...%`. Callers must use
it with `ESCAPE '\'` in SQL, as the module docstring says.

## Routes and entry points

None of its own. `tag_utils` defines no FastAPI router and no `register_*`
function; it is only ever called from the two tag modules below. There is
no HTTP endpoint that maps to this module directly.

## What calls it

Exactly two importers, both importing all three functions
(`from app.tag_utils import like_pattern, normalize_tag, normalize_tags`):

- `apps/api/app/contacts_tags.py:19` — contact tags (P20). `search_contacts`
  calls `normalize_tag(tag)` for the exact-tag filter and `like_pattern(q)`
  for the free-text search; `set_contact_tags` calls `normalize_tags(body.tags)`
  before replacing a contact's tag set. Its routes are registered by
  `register_contact_tags` (`contacts_tags.py`, wired into the app in
  `app/main.py:5193`): `GET /api/v1/contacts/search`,
  `GET /api/v1/contacts/tags`, `PUT /api/v1/contacts/{contact_id}/tags`.
- `apps/api/app/documents_tags.py:21` — document tags (P22). `search_documents`
  calls `normalize_tag(tag)` and `like_pattern(q)` the same way;
  `set_document_tags` calls `normalize_tags(body.tags)` before replacing a
  document's tag set. Its routes are registered by `register_document_tags`
  (`documents_tags.py`, wired into the app in `app/main.py:5211`):
  `GET /api/v1/document-search`, `GET /api/v1/document-tags`,
  `PUT /api/v1/documents/{document_id}/tags`.

No other importer was found among the files read for this page (the two tag
modules and `main.py`); a repo-wide grep was not possible in the git-free
workflow used here, so treat "exactly two importers" as verified for those
files, not as a whole-repo search result.

## What it reads and writes

Nothing directly. The module opens no file, runs no query, and keeps no
state — its only inputs are its function arguments and its only outputs are
return values or `ApiError` raises. The tables its callers touch on its
behalf are:

- `contact_tags` (`user_id`, `contact_id`, `tag`, `created_at`), created by
  migration `0027_contact_tags`; `contacts_tags.py` reads it in `_tags_for`,
  `search_contacts`, and `list_contact_tags`, and `set_contact_tags` deletes
  then re-inserts a contact's rows in it.
- `document_tags` (`tenant_id`, `document_id`, `tag`, `created_at`), created
  by migration `0028_document_tags`; `documents_tags.py` reads it in
  `_tags_for`, `search_documents`, and `list_document_tags`, and
  `set_document_tags` deletes then re-inserts a document's rows in it and
  records an audit event (`record_audit_event`, action
  `"document.tags.update"`).

Both callers scope every query to the caller (`contacts_tags.py` by
`user_id`, `documents_tags.py` by `tenant_id`), so normalization never sees
another user or tenant's tags.

## Tests

There is no test file dedicated to `tag_utils` itself. Coverage comes from
the two feature suites, which run against a temporary SQLite database
through `TestClient`:

- `tests/unit/test_contact_tags_p20.py` — imports `normalize_tags` directly
  (line 25) and `TestNormalize.test_normalize_and_limits` (line 41) tests it
  directly: `normalize_tags(["  VIP ", "vip", "Team  Lead", "عميل"])` must
  return `["vip", "team lead", "عميل"]`, and blank, 33-character, comma,
  percent, underscore, and 11-tag inputs must each raise `ApiError`. The
  endpoint tests in the same file (`test_tag_set_filter_search_and_listing`,
  `test_validation`, `test_isolation_between_users`) exercise
  `normalize_tag` and `like_pattern` indirectly through the contacts routes.
- `tests/unit/test_document_tags_p22.py` — does not import `tag_utils` at
  all; it exercises the module indirectly through the documents routes:
  `test_tag_filter_search_and_counts` (line 80) checks that
  `["Finance", "2026", "finance"]` is stored as `["2026", "finance"]` and
  that `tag="FINANCE"` matches, and `test_validation` (line 105) checks
  invalid tag sets are rejected.

`like_pattern` has no direct unit test in either file; it is covered only
indirectly by the `q=` search assertions in both suites (for example
`test_tag_filter_search_and_counts` searching `q="leg"`). No test was found
that names `like_pattern` or `normalize_tag` directly.

## Limits

- A tag is at most 32 characters and a set at most 10 tags (`MAX_TAG_LEN`,
  `MAX_TAGS`); both limits raise `400 VALIDATION_ERROR`, they are not
  silently truncated.
- The banned-character set is fixed in `_BAD_CHARS`; adding a character to
  it changes what both P20 and P22 accept, because both share this module.
- `like_pattern` only escapes for `LIKE ... ESCAPE '\'`; a caller that uses
  its output without that `ESCAPE` clause would treat `\%` and `\_`
  literally instead of as escaped wildcards.

# contacts_import — bounded CSV import of contacts (P21)

Source module: `apps/api/app/contacts_import.py`
Verified against current `main` at HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)", 2026-12-05); the module is byte-identical
to base commit `9f75c92`.

## What the module does

`import_contacts` implements one endpoint: a bounded CSV-text import of contacts
for the calling user only. The module docstring states it is "kept out of main.py
on purpose". Bounds are module constants: `MAX_ROWS = 200` data rows per call,
`MAX_CONTACTS_PER_USER = 2000` contacts per user in total, and the request body
caps `csv_text` at 200,000 characters (`ContactsImportRequest`, see below).

Pipeline, in order:

1. `parse_rows` — strips a leading BOM, sniffs the delimiter (`,`, `;`, `\t`,
   via `csv.Sniffer`, falling back to `csv.excel`), requires a header row with a
   `name` column, maps header aliases case-insensitively (`_ALIASES`: "full name" /
   "full_name" → `name`, "e-mail" / "email address" → `email`, "mobile" / "tel" →
   `phone`, "note" → `notes`), skips blank lines, and raises `ApiError`
   (`400 VALIDATION_ERROR`, "The file is empty" / "The first row must be a header
   with a name column") or `413 PAYLOAD_TOO_LARGE` past `MAX_ROWS`.
2. `validate_row` — rejects a blank name (`blank_name`), a malformed email
   (`invalid_email`, matched by `_EMAIL_RE`), or any field over its `LIMITS`
   entry (`name` 200, `email` 320, `phone` 40, `notes` 2000 → `{field}_too_long`).
   It also calls `_neutralise`, which prefixes a `'` to values starting with `=`
   or `@` so a later spreadsheet export cannot run them as a formula.
3. `import_contacts` — loads the caller's existing emails, then per row (row
   numbers start at 2, the header being row 1): rejected rows are recorded with
   row number and reason; rows whose email (lower-cased) already exists for this
   user or appeared earlier in the same file are skipped, never overwritten; rows
   past `MAX_CONTACTS_PER_USER` are rejected with reason `contact_limit`. With
   `dry_run` set, nothing is inserted but `created` still counts the rows that
   would be created. The response lists at most the first 50 rejections
   (`rejected[:50]`) while `rejected_count` is the full count.

## Routes / entry points

- `register_contacts_import` — the only entry point. It registers
  `POST /api/v1/contacts/import` (summary "Import contacts from CSV text
  (bounded)", tag `Contacts`) with handler `import_contacts`.
- Request body is `ContactsImportRequest` (`packages/contracts/contracts/__init__.py:554`):
  `csv_text: str` (`min_length=1`, `max_length=200000`), `dry_run: bool = False`.
- Auth/tenant: `import_contacts` takes `ctx: TenantContext = Depends(get_current_context)`
  (`app/deps.py:41`); every query is scoped to `ctx.user_id`.
- Response: `ok_response` (`app/envelope.py:41`) with status 200 and data
  `{dry_run, total_rows, created, skipped_duplicates, rejected, rejected_count}`.

## What calls it

Nothing found. `register_contacts_import` is defined but no call site was found
in `apps/api/app/main.py` at HEAD `8e3e5e4` — nor at base `9f75c92`. The fetched
`main.py` (5,748 lines) contains no occurrence of `contacts_import`,
`register_contacts_import`, or `p21`, and has no dynamic module registration
(no `importlib` / `import_module` / `walk_packages`). Every sibling module is
wired the other way: `main.py` imports and calls e.g. `register_memory_import(app, …)`
(line 5209) and `register_contact_tags(app)` (line 5193). A repo-wide search for
other callers was not possible — GitHub code search requires authentication
(HTTP 401) — so this is a finding, not a proof of absence: as far as `main.py`,
the single wiring point for all sibling `register_*` modules, shows, the route
is defined but not mounted on the app. See "Open items".

Related contact endpoints live directly in `main.py`, not in this module:
`list_contacts` (`GET /api/v1/contacts`), `create_contact`
(`POST /api/v1/contacts`), `update_contact`, `delete_contact`. The tags module
`app/contacts_tags.py` (`register_contact_tags`) is separate.

## What it reads and writes

Reads (all inside `import_contacts`, in one `db_session()` block,
`app/db.py:885`, after `conn.set_user_context(ctx.user_id)`, `app/db.py:798`):

- `SELECT lower(coalesce(email, '')) AS e FROM contacts WHERE user_id = ?` —
  the caller's existing emails, to build the duplicate set and the current total.

Writes (same block; skipped entirely when `body.dry_run` is true):

- `INSERT INTO contacts (id, user_id, name, email, phone, notes, created_at, updated_at)
  VALUES (?, ?, ?, ?, ?, ?, ?, ?)` — one row per created contact, id from
  `uuid4()`, timestamps from `utc_now()` (`app/db.py:666`). No other table is
  touched; no update or delete is issued, and duplicates are never overwritten.

Errors use `ApiError` (`app/deps.py:23`): `400 VALIDATION_ERROR` (empty file,
missing `name` column, no data rows), `413 PAYLOAD_TOO_LARGE` (over 200 rows).
A `csv_text` that is empty fails earlier at the contract (`min_length=1` → 422).

## Tests

`tests/unit/test_contacts_import_p21.py` — 9 tests in `TestContactsImport`,
all driving the endpoint through `TestClient(app)` imported from `app.main`:

- `test_happy_path_creates_rows` — 2 rows created, counted in the response and
  present in the DB (`import_contacts` + `parse_rows` + `validate_row`).
- `test_dry_run_writes_nothing` — `dry_run` reports `created: 1`, DB unchanged.
- `test_header_validation` — no `name` column → 400; blank input → 400; empty
  string → 422 (contract); header only → 400.
- `test_row_rejections_carry_row_number_and_reason` — expects
  `{2: blank_name, 3: invalid_email, 4: notes_too_long}`.
- `test_duplicates_skipped_never_overwritten` — existing and in-file duplicates
  (including different case) skipped; the original row keeps its name.
- `test_spreadsheet_formula_neutralised` — `=HYPERLINK(x)` / `@cmd` stored with
  a leading `'` (`_neutralise`).
- `test_row_cap_is_413` — 201 rows → 413 (`parse_rows`, `MAX_ROWS`).
- `test_header_aliases_and_semicolon_delimiter` — "Full Name;E-Mail;Mobile"
  header imports 1 row (`_ALIASES`, delimiter sniffing).
- `test_contacts_are_per_user` — a second user imports their own contact and
  does not see the first user's rows (`import_contacts` tenant scoping).

No other test file names this module. The tests were read, not run, in this task;
nothing here claims a passing test run.

## Open items

- **Route not wired up.** `register_contacts_import` has no call site in
  `main.py` at HEAD, so `POST /api/v1/contacts/import` is defined but, on the
  evidence of `main.py`, not mounted — yet `test_contacts_import_p21.py` imports
  `app` from `app.main` and expects the route to answer 200. Either the call
  `register_contacts_import(app)` is missing from `main.py`, or the route is
  mounted somewhere else that this check could not see (repo-wide code search
  needs auth). Needs an owner decision before the endpoint can be called live.

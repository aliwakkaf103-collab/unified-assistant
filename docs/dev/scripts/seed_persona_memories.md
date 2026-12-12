# `scripts/seed_persona_memories.py`

Developer page for `scripts/seed_persona_memories.py` (90 lines), read at base commit `0ac4617a`. Creates persona memory items on a running API from a JSON seed file (stage 2a of `docs/PERSONAL_KNOWLEDGE_FLOW.md`).

## What it does

`main()` (line 32) reads the seed list (default `seeds/persona_seed.local.json`, a gitignored file the user copies from `seeds/persona_seed.example.json`, lines 28 and 37), logs in with `POST /api/v1/auth/session` (line 51), and sends one `POST /api/v1/memory/items` per entry (line 71). Each item has source `seed-persona-v1` (`SEED_SOURCE`, line 29); `memory_type` defaults to `semantic`, `category` to `fact`, `sensitivity` to `internal`, `confidence` to 0.8 (lines 62 to 70). A non-201 response is printed and skipped.

Items enter as candidates. Only with `--approve` does it call `POST /api/v1/memory/items/{id}/approve` with `{"decision": "active"}` for each created item (lines 79 to 83). The docstring says to run `--approve` only after the owner has approved the list.

Auth: it reads `access_token` and `csrf_token` from the login response and sends both headers (lines 55 to 58), so it also works over plain HTTP.

## Inputs

`--api-url`, `--email` required; `--password` or the `A30_SEED_PASSWORD` environment variable, else a `getpass` prompt (lines 36 and 41); `--file`; `--approve`. The seed file must be a non-empty JSON list, else exit 2 (lines 45 to 47). Exit 1 when login fails. Uses `httpx`.

## Who calls it

Nobody. Named in `docs/PERSONAL_KNOWLEDGE_FLOW.md` and `docs/dev/REPO_MAP.md`. No test found.

## Notes

The script is written for one named person's seed data; this repo holds only the example seed file. The local seed file with real personal facts must not be committed (`seeds/.gitignore` line 1 ignores it).

## Not verified

Not run. Idempotency: running it twice creates a second set of candidates; the script does not check for existing items.

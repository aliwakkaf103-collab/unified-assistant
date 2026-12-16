# `scripts/import_chatgpt_export.py`

Imports a ChatGPT export into a running A30 API as documents and candidate memories.

## What it does

Two modes (`--mode`, default `both`). `documents` uploads each conversation as markdown through `POST /api/v1/documents/upload` (split into parts by `split_markdown`, `import_chatgpt_export.py:64`). `memories` sends each substantive conversation to the Gemini API (`distill`, `:100`, URL at `:108`) and files up to 3 facts per conversation as candidate memory items through `POST /api/v1/memory/items`, source `chatgpt-import`; nothing is active until the owner approves (`:4-11`). It logs in with `POST /api/v1/auth/session`, lists existing documents and memory subjects first, and skips duplicates, so it can be resumed. Calls are paced (default 1 s between API calls, 4 s between model calls).

## Usage

```
A30_IMPORT_PASSWORD=... GEMINI_API_KEY=... \
python scripts/import_chatgpt_export.py --api-url URL --email EMAIL --input export.zip [--mode both] [--dry-run]
```

## Arguments

- `--api-url` (required), `--email` (required), `--input` (required: `conversations.json` or zip).
- `--password`: default env `A30_IMPORT_PASSWORD` (`:152`). Prefer the env var so it stays out of shell history.
- `--mode documents|memories|both` (`:154`).
- `--max-conversations N` (0 = all), `--min-messages N` (default 4), `--delay` (1.0), `--distill-delay` (4.0), `--dry-run` (`:155-159`).
- Env: `GEMINI_API_KEY` (needed for memories mode unless `--dry-run`, `:163-167`), `A30_IMPORT_STATE` (resume file, default `/tmp/w/chatgpt_import_state.json`, `:37`), `A30_IMPORT_MODEL` (default `gemini-3.5-flash-lite`, `:38`).

## Exit codes

- `0`: run finished; the last line is a stats JSON (stats printed at `:298`, return at `:299`).
- `1`: login failed (`:181`).
- `2`: no password, or no `GEMINI_API_KEY` in memories mode (`:163`, `:167`).

## Reads

- The export file; existing documents (`GET /api/v1/documents`) and memory subjects (`GET /api/v1/memory/search`) on the target API; the state file.

## Writes

- Documents and candidate memory items on the target API; deletes documents it finds incomplete (`DELETE /api/v1/documents/{id}`); rewrites the state file.
- Sends conversation text to Google's Gemini API in memories mode. Personal data leaves the machine, so use it deliberately, and never on a free-tier key you cannot afford to rate-limit.

## Called by

- Manual. Imports helpers from `convert_chatgpt_export.py` (`:34`).
- No unit test imports this script.

## Notes

Do not commit the export, the state file or credentials. Run with `--dry-run` first.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.

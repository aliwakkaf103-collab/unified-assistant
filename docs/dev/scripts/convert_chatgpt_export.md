# `scripts/convert_chatgpt_export.py`

Converts a ChatGPT data export into one markdown file per conversation.

## What it does

Loads `conversations.json` from a file or from inside a `.zip` (`load_conversations`, `convert_chatgpt_export.py:29`). For each conversation it walks the latest branch (`iter_messages`, `:40`), keeps only `user` and `assistant` text messages (`message_text`, `:76`), and writes `NNNN-<slug>.md` (`:123`). Empty or system-only conversations are skipped (`:120`). Nothing is sent anywhere (see the module docstring).

## Usage

```
python scripts/convert_chatgpt_export.py --input conversations.json --out-dir out/
```

## Arguments

- `--input` (required): `conversations.json` or the export zip (`:97`).
- `--out-dir` (required): created if missing (`:98`, `:103`).

## Exit codes

- `0`: finished (`:127`). The summary line prints conversations read and files written.
- Exits with a message if a zip holds no `conversations.json` (`:34`).

## Reads

- The export file only.

## Writes

- One markdown file per conversation under `--out-dir`. Speaker headings are Arabic (`:118`).

## Called by

- Manual. `import_chatgpt_export.py` imports `iter_messages`, `load_conversations`, `message_text` and `slugify` from it (`import_chatgpt_export.py:40`).
- Output is meant for `POST /api/v1/documents/upload` (module docstring).
- Test: `tests/unit/test_chatgpt_export_converter.py`.

## Notes

The export is personal data. Keep the input and output out of git.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.

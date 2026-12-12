# `scripts/check_env_drift.py`

Compares environment variables the code reads with the keys declared in `render.yaml`.

## What it does

Scans `*.py` under `apps`, `packages` and `scripts` for `os.getenv`, `os.environ.get` and `os.environ[...]` with a literal upper-case name (`READ_RE`, `check_env_drift.py:22`; `vars_read_by_code`, `:27`). It reads `- key: NAME` entries from `render.yaml` (`vars_declared_in_render`, `:37`). `compare` (`:42`) returns two lists: declared but never read, and read but not declared. `PORT`, `RENDER_GIT_COMMIT`, `RENDER` and `RENDER_EXTERNAL_URL` are treated as platform-provided (`:24`).

## Usage

```
python scripts/check_env_drift.py [--strict]
```

## Arguments

- `--strict`: exit 1 when `render.yaml` declares a variable no code reads (`:55-57`). Without it the script only reports.

## Exit codes

- `0`: report printed, or `--strict` and nothing declared-but-unread (`:58`).
- `1`: `--strict` and at least one declared-but-unread key (`:57`).

## Reads

- Python files under `apps/`, `packages/`, `scripts/`; `render.yaml`.

## Writes

Stdout and stderr only.

## Called by

- Not wired into a workflow in this tree.
- Test: `tests/unit/test_env_drift_h08.py`.
- Docs: `docs/ENV_VARS_REFERENCE.md` names it as the comparison tool; `docs/BACKLOG.md`.

## Notes

Variables read through a helper or a non-literal name are invisible to the regex. Read-but-undeclared names are information, not failures (`:3-9`).

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.

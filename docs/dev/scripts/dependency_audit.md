# `scripts/dependency_audit.py`

Offline report of declared and installed dependency versions.

## What it does

`build_report` (`dependency_audit.py:52`) parses `requirements.txt` (`parse_requirements`, `:23`) and `apps/web/package.json` (`parse_package_json`, `:38`). Per dependency it reports the specifier and whether it is pinned (`==` for Python, an exact `x.y.z` for JS). For Python it adds the installed version from `importlib.metadata` (`installed_version`, `:36`). It calls no vulnerability service (`:5-6`).

## Usage

```
python scripts/dependency_audit.py [--json]
```

## Arguments

- `--json`: full report as JSON; default prints only the summary counters (`:70-75`).

## Exit codes

- Always `0` (`:76`). A missing input file yields an empty list for that side (`:53-56`).

## Reads

- `requirements.txt`, `apps/web/package.json`, installed Python metadata.

## Writes

Stdout only.

## Called by

- Manual. `docs/handover/MONTHLY_ROUTINE.md` (around line 66) puts it in the monthly routine.
- Test: `tests/unit/test_dependency_audit_h10.py`.

## Notes

Exit code does not signal unpinned or missing packages. Read the summary counters.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.

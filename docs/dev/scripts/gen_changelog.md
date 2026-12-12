# `scripts/gen_changelog.py`

Builds a changelog section from git commit subjects.

## What it does

Runs `git log --no-merges --pretty=%s` over a range (`git_subjects`, `gen_changelog.py:51`). A subject that starts with a track id such as `E02:` or `H05 -` is grouped under that lane letter (`TRACK_RE`, `:17`; `LANES`, `:18-22`; `parse_subject`, `:25`). Everything else goes under Other. Merge subjects are dropped (`render`, `:33`). Output is markdown printed to stdout.

## Usage

```
python scripts/gen_changelog.py [--since REF] [--until REF] [--title "Release X"]
```

## Arguments

- `--since REF`: start of range, exclusive. Without it the whole history up to `--until` is used (`:52`).
- `--until REF`: default `HEAD` (`:61`).
- `--title`: section heading, default `Unreleased` (`:61`).

## Exit codes

- `0` (`:62`). `git` failing (not a repo, unknown ref) raises `CalledProcessError`.

## Reads

- Local git history. No network.

## Writes

Stdout only. Redirect to a file yourself.

## Called by

- Manual. A generated file exists at `docs/release/CHANGELOG_since_53d68ff8.md`; this page does not claim it was produced by this script.
- Test: `tests/unit/test_gen_changelog_j09.py`.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.

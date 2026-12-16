# `scripts/pinning_review.py`

Developer page for `scripts/pinning_review.py` (75 lines), read at base commit `0ac4617a`. Classifies each Python requirement by how tightly it is pinned (task I10). It never edits `requirements.txt`.

## What it does

- `parse_requirements()` (line 22) reads name and version spec from each line using `REQ_RE` (line 19), skipping blanks and lines starting with `#` or `-`.
- `classify()` (line 41) returns `unconstrained`, `exact` (`==`), `compatible` (`~=`), `open-lower-bound` (a lone `>=`) or `bounded`.
- `review()` (line 53) looks up the installed version with `importlib.metadata` (`installed_version()`, line 34) and suggests `name==installed`. Risk is `review` for `open-lower-bound` and `unconstrained`, else `ok`.
- `constraints_text()` (line 64) joins the suggestions.

Run as a script (line 68) it reads `requirements.txt` at the platform root. With `--constraints` it prints the suggested constraints file; otherwise one line per requirement and a total of how many need review. It always exits 0.

## Who calls it

Nothing under `.github/`. Listed in `docs/dev/REPO_MAP.md`. Tests: `tests/unit/test_pinning_review_i10.py` (cases not read).

## Not verified

The output depends on what is installed where it runs, so suggested versions are not a lockfile. `requirements-constraints.txt` (used in `a30-source-validation.yml`) was not compared with this script's output.

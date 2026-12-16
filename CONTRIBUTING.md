# Contributing

This repository is currently a private consolidation of the A30 platform and
the Korona assistant into one project. Contributions land through the project
owner's review pipeline only.

## Ground rules

- Tests and lint pass before any merge: `pytest -q` and `ruff check .`.
- No secrets, credentials, personal data, or live exports in code, tests,
  docs, prompts, or history.
- Do not add an umbrella license file or change attribution; existing
  third-party notices (for example the Unicode v3 notice) stay intact.
- Freeze, never delete, roadmap items the owner has frozen.
- Dependency changes need a pinned version and a recorded reason.

## Layout

See `docs/UNIFICATION.md` for the consolidation plan and `README.md` for the
platform overview.

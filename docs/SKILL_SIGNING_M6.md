# M6 slice 1: signed skill versions

Every publish and rollback now stores a SHA-256 of the canonical manifest plus description (`skill_versions.manifest_hash`) and, when `A30_SKILL_SIGNING_KEY` is set, an Ed25519 signature and key id. Code: `apps/api/app/skill_signing.py`. Migration `0047_skill_version_signing` (additive columns). Tests: `tests/unit/test_skill_signing_m6.py`.

- No key configured: versions are stored unsigned. This is reported as `unsigned`, never as valid.
- Rollback refuses a stored version whose hash or signature no longer matches (409 CONFLICT, "integrity check").
- Execute of a published skill refuses when its latest signed version no longer matches the live manifest.
- `GET /api/v1/skills/{id}/history` items gain `manifest_hash` and `signed`.
- Generate a key: `python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`, set it only in Railway variables.

Slice 2: `POST /skills/{id}/test` report gains `evidence` (manifest_hash of the exact content tested, `scanners.applicable=false` for manifest-only skills, no scanner is run or pretended). Publish refuses with 409 when the content changed after the test (stale evidence). Not built yet: approver-not-creator rule, bandit/semgrep for code artifacts (none exist). Status: unit-gated; NOT live-probed.

## Separation of duties (M6)

Set `A30_REQUIRE_SEPARATE_APPROVER=true` to refuse publishing a skill by the user who created it (403 POLICY_DENIED). Off by default because a single-user tenant could never publish. Unit-tested only; not live-probed.

## Secret scanner (M6)

`POST /skills/{id}/test` now scans the manifest and description with the platform secret patterns. A hit fails the test report (the matched text is never returned, only a count). The report evidence lists the scanner. Manifests have no code artifact, so no code scanner exists; one would be built only when a skill can carry code.

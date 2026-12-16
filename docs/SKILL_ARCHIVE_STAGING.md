# Review-only skill archive staging

Stage one reviewed archive as reference drafts. Pass its independently
recorded SHA-256 digest and a short source namespace. The command reads only
SKILL.md members, checks bounded paths and file sizes, and records each member's
hash. It does not unpack files, install dependencies, copy instruction text,
publish skills, or execute anything. Keep the original archive in its approved
private library. Matching digests establish provenance, not permission to use
or redistribute the source.

Each draft grants no tools, egress or permissions and budgets zero cost. The
sandbox refuses to run reference-only manifests even with approval supplied.
The dry run displays no steps. To support a real use case, review the original
and create a separate first-party implementation with explicit permissions,
validated typed inputs and tests. Do not wire imported prose into system or
agent instructions. No runtime integration or external provider is required
for staging.

A saved multi-archive draft manifest can be verified offline without opening the ZIP files or loading their instructions:

```
python scripts/verify_skill_reference_manifest.py --manifest skill-reference-drafts.json
```

Use `--sha256 <known-digest>` when you have a trusted checksum for the saved JSON. The checks cover canonical draft metadata, exact namespaces, member and archive checksum format, and empty tools, permissions, and execution steps. They do not independently verify the original archive bytes or grant approval.

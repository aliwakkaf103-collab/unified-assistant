# MCP catalog intake and local connector foundation

Cataloged, verified and active are separate counts. An official registry row
proves only that metadata exists. The snapshot admits valid latest identities,
ignores package, network and description fields, records its source and timestamp,
and gives each entry reference-only state. It never contacts an individual server,
installs a package, stores credentials or confers runtime permissions. Reference
rows cannot enter the registrar. No catalog-derived connector is enabled.

Run the standalone snapshot once to create a new local file:

```
python scripts/catalog_mcp_registry.py --target 1001 --output mcp-reference-index.json
```

This initial crawl is bounded by pages, time and payload size. Reruns should not
be made for each request. Before scheduling routine syncs, implement the upstream
incremental checkpoint and tombstones, retry/backoff, plus a private destination.
Upstream aggregation guidance: https://modelcontextprotocol.io/registry/registry-aggregators

The local registrar accepts an in-process MCP server from trusted application code,
not a registry descriptor, URL, stdio program or install recipe. Only named tools
with an independent read-only review, compatible annotations and a matching per-run
agent allowlist can execute. Non-read-only tools are disabled, even if a generic
approval flag is present. Results are marked untrusted with provenance and bounded.
A real remote connector needs a separate trust, egress, credential and tenant review.

Benchmarked one live pull: 1,086 distinct cataloged identities in 2.029 seconds over
11 sequential pages, 14 rows withheld by the intake validation, no real connector
verified and no registry-backed connector activated. This measures one metadata
snapshot, not sustained hourly throughput or working integration additions.

For a snapshot already saved locally, verify its schema, reference-only state,
counts and optional known hash without networking:

```
python scripts/verify_mcp_reference_index.py --snapshot mcp-reference-index.json
```

Add `--sha256 <known-digest>` to check exact bytes, and `--previous <older-index>`
to compare with an older saved snapshot. A missing entry is reported as not seen
in that snapshot, not removed or unavailable. The comparison does not run a
registry refresh or independently attest to registry authorship.

### Offline checkpoint merge for a saved window

`merge_mcp_registry_window.py` is the offline merge half only. It does not fetch the window, schedule a job, or promote the old 1,086-row partial snapshot to a full registry baseline. A capture records the official source, `started_at_utc`, `finished_at_utc`, an explicit completion flag and each page's `requested_cursor`, `requested_since` and registry `response`. `--checkpoint` takes a prior verified observation state, or `--partial-seed-at` starts an explicitly partial observation history from a reviewed cutoff. Follow the official `updated_since` and cursor contract if a capture is authorized separately.

The merger requires the same cutoff on every page (prior checkpoint minus two minutes), a complete cursor chain and exact official per-version status timestamps. It advances to the capture start, not finish, only after the entire saved window verifies. It preserves explicit deprecations/deletions, ignores stale status in the overlap and never treats an omission as removal. When latest flags conflict across versions, it withholds that name from candidate counts instead of using version sort order. Only name, version, status, latest flag and timestamp survive; no install fields, links, authorization or tool permissions are emitted. Current proof is synthetic fixtures only. No new captured window was applied to the real snapshot.

Official behavior: https://modelcontextprotocol.io/registry/registry-aggregators and https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/api/official-registry-api.md

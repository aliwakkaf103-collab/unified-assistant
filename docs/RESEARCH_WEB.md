# Web research (M5)

The research agent can search the web and read pages. Off by default.

- Enable: `A30_SEARCH_PROVIDER=brave|tavily`, `A30_SEARCH_API_KEY=<free-tier key>`. Daily cap per tenant: `A30_SEARCH_DAILY_LIMIT` (default 20, UTC day, table `web_search_usage`, migration 0044).
- Flow: a `research` task gets a `web_search` step, then `web_fetch` of the top 3 results. Fetches go through the SSRF-safe fetcher (private, loopback, link-local and non-http targets are blocked).
- Fetched text is untrusted data. Reading it taints the task (`policies.taint`), so nothing derived from it can auto-approve above read-only.
- Result carries `sources[]` = `{n, url, title, fetched_at, excerpt<=500}`. The synthesis prompt asks for `[n]` citations and for conflicts to be named. That part is prompt-level, not deterministic.
- Quota exhausted or provider off: the task still answers from tenant knowledge and records `web_search_note`.
- Keys never appear in errors or logs (`safe_error`).
- Status: deployed 2026-12-06 with Tavily free tier set on the mirror. `GET /api/v1/tools` lists both tools live (low risk). A live search and fetch are NOT probed: the mirror runs with the worker off (`A30_WORKER_DISABLED=true`), so no research task executes there.

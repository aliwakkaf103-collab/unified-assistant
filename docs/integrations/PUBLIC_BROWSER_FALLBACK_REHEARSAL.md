# Public browser fallback: smallest chat-to-browser demonstration

**Proven now:** actual project Web chat API and an emulated delivery to/from the Telegram webhook both launch a real local sandboxed Chromium instance, read a page title generated only after rendering a loopback fixture, and return the title as a local test result. **Later verified:** one public title through the local Web app, see the final section. A hosted browser or real Telegram delivery is not verified. Gmail browsing, consent, drafts and writer permissions are unchanged.

## First live read-only candidate

One request: “Open https://playwright.dev/docs/intro and tell me the page title.” The [public Playwright installation docs](https://playwright.dev/docs/intro) were checked independently for suitability and the page title. They need no account and there is no project connector selected for this target. This is a one-off navigation and read, never a monitoring job, account, form or public post. A different query or arbitrary URL is not in this demo's scope.

The live result must come from the project chat → configured planner route → hosted Chromium → page title → same chat, with the actual final URL. A manually operated browser and a web fetch do not count as this demo. IANA advises not relying on its documentation example domains for testing, so `example.com` is not the target.

## What was run

`scripts/rehearse_public_browser_chat.py <pinned Playwright node_modules>` starts the actual application API handlers with a fresh local DB and a synthetic owner. The only browser action is in an in-process development fixture that cannot be enabled by a remote request and is blocked in staging or production. Both surfaces launch a real Chromium process in a fresh network namespace with only loopback. It sends one GET to the fixed fixture URL; no vendor credentials or saved session are present. The initial HTML title is a placeholder, then a browser-side script generates a random title. The chat reply contains the rendered title and explicitly says that the public site was not opened.

Test negatives cover forwarded text, mismatched Telegram sender, attached content, arbitrary site, staging, and the browser being unavailable. The fixture bypasses the phone planner and excludes the page result from voice, model history, autotitle, memory extraction and verified external-source export. This deterministic narrow routing is a local acceptance fixture, not the design of a general natural-language browser planner.

## What is missing for a hosted project run

- No verified hosted browser endpoint is configured and bound to this app's chat flow. Existing repository Playwright test/MCP tooling and an archived Cloudflare Browser Run test are not that integration. Choose an approved, isolated, credential-free browser worker or an approved existing provider account with known cost and policy. No provisioning is part of this rehearsal.
- Wire one typed server-only action, `read_page_title` with a fixed target ID, to that worker. The worker needs a fresh signed-out context, no external browser state, a verified HTTPS origin and an independent egress policy. Allow only the reviewed origin/path and GET with no redirects, form submissions, subrequests, downloads or arbitrary attributes/JavaScript from chat. Reject IP/private-network routes and unexpected final URLs. Keep page content untrusted, extracted to bounded title text, and never pass it as instructions. Use a bounded deadline and skip model/memory handling. Keep worker waits outside the application write transaction for a hosted run.
- Prove the egress limits in isolated staging with fake endpoints before enabling the single public endpoint. Enable for one approved test project only, issue the same Web chat request (and separately Telegram if desired), verify real browser evidence for the navigation/title and record the result in that chat. On any failure, say no verified public read took place; do not switch to search or a guessed answer. Do not enable general browsing or Gmail routes from this pilot.

Source on example domains: https://www.iana.org/help/example-domains .

## One-shot local live checkpoint

After the fixture passed, the same local Web chat path was verified against the one public URL above, without a hosted browser or persistent worker. The acceptance harness explicitly installs one process-local permit. It starts a new Chrome process with no user profile, no effective OS capabilities, only loopback and no host network routes. Chrome starts the pinned navigation and asks for its single document over a pipe. The supervising read broker has no generic URL input. It resolves only that host, rejects non-global DNS answers, pins one address to its connection, verifies the HTTPS certificate for the host, and sends one fixed GET for `/docs/intro`. No redirects or retries, cookies, credentials, proxies, generic network socket into Chrome, subresource fetch, form submission or script execution. Returned HTML is bounded and passed to Chromium as the GET response. Chromium verifies the target URL and reads the actual document title; the app records and returns that title and source link in the same chat. This is a brokered browser navigation, not a direct connection from Chromium to the Internet.

The local Web chat returned `Installation | Playwright` from https://playwright.dev/docs/intro and declined a same-process retry. The one-shot public run did not use Telegram delivery, a hosted project instance or a persistent browser capability. Default project behavior stays off. No Google consent, Gmail account, payment, deployment, or publication was involved. The earlier Telegram and broader browser fallback results remain local fixtures. A persistent hosted path still needs the approved worker, owner policy, capacity, and rollout checks above.

The default replay is offline and exercises the same browser relay with a synthetic page:

```sh
python scripts/rehearse_pinned_public_browser_chat.py apps/web/node_modules
python -m pytest -q tests/unit/test_public_browser_egress.py
```

`--one-public-read` is only for an authorized single live check, not a recurring test or a retry after an uncertain run.

## Connector-first choice in Syrian Arabic and English

The next local rehearsal adds one decision before launching a browser. Natural questions about the supported FastAPI public release use the existing GitHub release adapter with an exact synthetic record. For an independent title question about the fixed Playwright assertions documentation path, for which there is no matching connector in this policy, an approved browser route opens a distinct documentation fixture in real isolated Chromium. Only the actual browser produces its rendered fixture title. No external request or account is involved and these results are labeled as fixtures.

The Web chat and Telegram webhook use the same decision. Browser availability does not override a matching connector. A missing or unverified release, browser denial, unknown target, mixed request, forward, wrong sender, or attachment does not launch the browser or claim success. Normal non-lookup chat is not a browser request. The rehearsal is restricted to the local owner and exact request types. It cannot be combined with a live read permit; the one-shot live allowlist was not extended to the assertions page. This tests route choice and safety, not unrestricted routing or live Telegram delivery.

```sh
python scripts/rehearse_public_read_routing.py apps/web/node_modules
python -m pytest -q tests/unit/test_public_read_plan.py
```

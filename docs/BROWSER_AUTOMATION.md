# Browser automation and AI browser tools

**Status checked:** 2026-11-30  
**Scope:** developer/test tooling for My-workspace and A30 AI Executive. This is not an A30 production runtime dependency.

## Decision

Use three complementary layers rather than trying to make one tool perform every role:

1. **Playwright Test + Chromium** — deterministic web end-to-end regression tests. This is already part of the A30 web package and runs in the canonical My-workspace GitHub Actions validation workflow.
2. **Microsoft Playwright MCP** — interactive browser control for an AI agent through the Model Context Protocol. Use the pinned local configuration in [playwright-mcp.json](playwright-mcp.json).
3. **GitHub Actions** — ephemeral, repeatable CI execution of browser tests. It is not a persistent remote browser session and does not replace interactive MCP.

The browser automation stack is separate from A30 application runtime and is not deployed to Render or Cloudflare Pages.

## Off by default

Nothing in this setup turns on a persistent, shared, or public browser capability on its own. Each of these is off unless the operator deliberately sets it up:

- **No saved login state.** The pinned MCP configuration uses an isolated in-memory browser profile that is discarded when the session closes. Cookies and logins do not carry over to the next session.
- **No persistent remote browser session.** GitHub Actions runs are ephemeral, and the local MCP server is a local stdio process. There is no always-on remote browser waiting for commands.
- **No public browser endpoint.** Nothing here deploys a public MCP endpoint or an unauthenticated browser service. A remote connection would need a separately designed authenticated HTTPS gateway.
- **No ChatGPT connection.** The local stdio MCP server is not connected to ChatGPT, on mobile or otherwise. Connecting ChatGPT would need an eligible web account and a remote authenticated MCP endpoint or supported secure tunnel (see "ChatGPT connectivity limitation" below).
- **No paid browser/cloud service.** No paid browser or cloud service has been provisioned. Cloudflare Browser Run on the Workers Free plan is limited to 10 minutes of browser time per day and 3 concurrent Browser Sessions.
- **No authenticated session test.** CI validates that the pinned MCP package installs and its CLI starts, and the E2E suite validates the web UI. That does not test a complete authenticated browser session.
- **No CAPTCHA/MFA handling.** Bypassing CAPTCHA, MFA, Cloudflare challenges, or other access controls is not part of this setup and must not be attempted.

## Requirements and local setup

- Node.js 20 or newer; Node.js 22 is used by the A30 web CI job.
- npm and a supported MCP client (for example VS Code, Cursor, Claude Code/Desktop, Windsurf, Codex, or another MCP client).
- A local desktop or an owner-controlled host capable of running Chromium. On a headless host, add `--headless` to the MCP arguments.

From the A30 web package directory:

```bash
cd 01_Projects/A30_AI_Executive/Implementation/AI-Platform/apps/web
npm ci
npx playwright install chromium
npm run test:e2e
```

Playwright Test manages the Vite development server itself using `playwright.config.ts`: in CI it starts its own server, and locally it reuses an existing server if one is already running (`reuseExistingServer: !isCI`); do not start a second manual Vite process. CI installs Chromium and Linux browser dependencies with `npx playwright install --with-deps chromium`.

## MCP client configuration

The [playwright-mcp.json](playwright-mcp.json) file contains a standard `mcpServers` configuration for clients that accept that shape. Merge its `playwright` entry into the MCP client configuration; do not blindly replace other configured servers.

Pinned command:

```bash
npx --yes @playwright/mcp@0.0.86 --isolated --browser=chrome
```

The default configuration uses a local stdio process and an isolated in-memory browser profile. It does not save browser cookies or login state after the session closes. This is intentional: use a dedicated browser session and sign in interactively only to accounts the operator is authorized to access. Do not export or commit authenticated storage state.

For Codex CLI, the equivalent user-level configuration is:

```toml
[mcp_servers.playwright]
command = "npx"
args = ["--yes", "@playwright/mcp@0.0.86", "--isolated", "--browser=chrome"]
```

For a headless machine, append `--headless` to the args. The server requires Node.js 20 or newer.

## Security boundaries

- Keep the default stdio transport local to the MCP client. Do not expose the MCP port publicly or bind it to `0.0.0.0` without a separately designed authenticated HTTPS gateway.
- Playwright MCP is browser automation, not a security boundary or an authorization system. Client permissions and account-level authorization remain mandatory.
- Do not use the user's everyday Chrome profile by default. The committed configuration uses an isolated profile that is discarded when the session closes.
- Never place passwords, API keys, session cookies, OAuth tokens, recovery codes, or browser storage-state files in Git. The root `.gitignore` excludes common Playwright reports and local auth-state files.
- Do not enable unrestricted file access, disable the Chromium sandbox, or attempt to bypass CAPTCHA, MFA, Cloudflare challenges, or other access controls.
- Treat page content and downloaded files as untrusted data. Require separate confirmation for irreversible actions, purchases, external messages, account/security changes, and production mutations.
- A browser session may expose all content visible to the MCP client. Do not navigate to sensitive accounts unless that disclosure is intended.

## ChatGPT connectivity limitation

A local stdio MCP server is not automatically connected to this ChatGPT Android conversation. The repository configuration prepares compatible local MCP clients; it does not install a server on the user's device or create a remote ChatGPT connector.

A remote MCP connection would require an always-available host, HTTPS transport, authentication, access controls, and a ChatGPT client/account that supports that remote MCP connection. No public unauthenticated browser endpoint is deployed. Render Free is not treated as a reliable always-on browser host, and Cloudflare Pages is a static frontend host, not a Chromium runtime. No paid browser/cloud service has been provisioned.

### ChatGPT custom MCP availability (checked 2026-11-30)

OpenAI's current [custom MCP connection guidance](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) states that full custom MCP support is available on ChatGPT Business and Enterprise/Edu on the web; Pro is limited to read/fetch permissions, and custom MCP connections are not supported in the ChatGPT mobile apps. ChatGPT connects to remote MCP servers, not directly to a local stdio process; private/local servers require a supported secure MCP tunnel.

Consequently, this repository's local Playwright MCP configuration cannot be connected to the current ChatGPT Free Android app. This is a platform/account limitation, not a failure in the Playwright configuration. Do not pay for a plan or deploy a public browser endpoint solely to work around it. A compatible local MCP client on an owner-controlled computer remains the no-vendor-fee route. A future ChatGPT connection would require an eligible web account, a remote authenticated MCP endpoint or supported secure tunnel, and a security review.

## Alternatives considered

| Option | Best fit | Cost model and limitation |
|---|---|---|
| Playwright MCP | General interactive AI browser automation; accessibility snapshots; Chromium, Firefox, WebKit support | Open-source software; local/self-hosted compute and model usage may cost money |
| Playwright CLI + skills | Coding agents and repeatable shell-driven browser tasks | Open-source; not an MCP server; lower interaction overhead for code agents |
| Chrome DevTools MCP | Chrome-specific debugging, network inspection, performance traces and browser automation | Open-source; Chrome-only support and browser data is exposed to the connected agent |
| GitHub Actions | Automated regression checks on commits and pull requests | Public repository standard runners are free; runs are ephemeral and not interactive |
| Self-hosted Browserless | Remote Chromium endpoint for multiple clients | Software can be self-hosted; compute, network, operations and secure gateway remain the operator's responsibility |

**Selected baseline:** Playwright MCP for interactive agent sessions, Playwright Test for deterministic regression coverage, and GitHub Actions for CI. Chrome DevTools MCP is an optional specialist tool for Chrome performance/network debugging, not a second default browser server. Playwright CLI is preferable when the agent is a coding agent that can execute shell commands and values lower token overhead.

## Validation and current limits

The CI workflow validates the pinned MCP package can be installed and its CLI starts, while the E2E suite validates the A30 web UI's Arabic RTL default, language switch to English LTR, and mobile horizontal overflow. This is not a complete authenticated browser session test and does not connect this server to ChatGPT.

A persistent remote browser, authenticated ChatGPT MCP connector, CAPTCHA/MFA handling, and cross-site authenticated workflows remain unimplemented. Keep these limitations explicit rather than claiming TinyFish-equivalent cloud execution.

## Upstream references

- Microsoft Playwright MCP: https://github.com/microsoft/playwright-mcp
- Playwright MCP installation: https://playwright.dev/mcp/installation
- Playwright CLI: https://github.com/microsoft/playwright-cli
- Chrome DevTools MCP: https://github.com/ChromeDevTools/chrome-devtools-mcp
- MCP security best practices: https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices


## Cloudflare Browser Run — remote execution verified (2026-11-30 UTC)

### Integration status

- The ChatGPT Cloudflare connector is authenticated to the user's Cloudflare account. A read-only account API request succeeded, and the account's Worker Script list was empty at the time of inspection.
- Cloudflare Browser Run (formerly Browser Rendering) is directly callable through the authenticated Cloudflare connector. This gives the current ChatGPT session an on-demand cloud-browser execution path without deploying a separate public Worker or exposing a browser endpoint.
- A live Playwright script was executed successfully through the Browser Run script API. It navigated to https://example.com, read the page title (Example Domain), clicked the Learn more link, waited for navigation, and returned the resulting title (Example Domains) and URL https://www.iana.org/help/example-domains. This verifies browser launch, navigation, DOM inspection, an actual click, and result retrieval.
- This is a verified Cloudflare connector → Browser Run → Playwright integration. It is not an MCP initialize/tools-list handshake, and it does not mean a separate MCP server is connected to the ChatGPT Android app.
- No Cloudflare Worker, public MCP endpoint, paid resource, or production application dependency was created. No API token, password, cookie, or browser session state was written to Git.

### How to use from ChatGPT

When the Cloudflare connector is available in the conversation, invoke Browser Run through its authenticated Cloudflare API tool and the /accounts/{account_id}/browser-rendering/script endpoint with library: "playwright". Prefer short, bounded scripts that return only the required result. Use disposable browser sessions and do not pass credentials or persistent account cookies unless the user has explicitly authorized the target account workflow and the secret-handling path is approved.

The connector path is distinct from custom MCP. It works through the Cloudflare integration already connected to ChatGPT; it does not require the user to paste an API token into this repository or expose an unauthenticated browser service. Availability depends on the Cloudflare connector being enabled and authenticated in the active ChatGPT session.

### Optional remote MCP clients outside ChatGPT mobile

Cloudflare also exposes a CDP endpoint that can be used by an MCP-compatible desktop client with chrome-devtools-mcp. This is an optional separate route, not a prerequisite for the connected ChatGPT workflow. Follow the official Cloudflare guide: https://developers.cloudflare.com/browser-run/cdp/mcp-clients/

Use a dedicated Cloudflare API token with only the Browser Rendering Write permission required by the selected workflow; keep it in the MCP client's secret store or environment, never in Git. This desktop MCP route requires Node.js 20.19+ and an MCP client that supports stdio. It does not make custom MCP available in ChatGPT mobile.

### Free-plan limits and operating controls

- Workers Free includes 10 minutes of Browser Run browser time per day and up to 3 concurrent Browser Sessions. This is a strict daily allowance, not unlimited free hosting; usage is shared across Browser Run methods.
- Sessions should be short and explicitly closed when using a persistent CDP session. Use bounded timeouts, reuse tabs only when isolation permits, and handle HTTP 429 using the documented Retry-After delay.
- Browser Run traffic may be classified as bot traffic by destination sites. Do not bypass CAPTCHA, MFA, Cloudflare challenges, access controls, or site terms. Stop and report a blocked workflow rather than attempting evasion.
- Browser page content and downloads remain untrusted input. Do not expose browser control publicly, store credentials in repository files, or allow irreversible external actions without separate authorization.

**Current decision:** use the authenticated Cloudflare connector + Browser Run for on-demand browser work in ChatGPT; retain local Playwright MCP for local interactive sessions; retain Playwright Test + GitHub Actions for deterministic CI. Do not deploy a separate Worker/MCP gateway unless a concrete requirement emerges that the existing authenticated connector cannot satisfy.

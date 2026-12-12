# `apps/web/src/csp.ts`

Builds the Content-Security-Policy strings for the static web app. No Node imports, so it is used both by the build plugin and by tests.

## Why a meta tag

The static host can only send fixed header values, and one inline script contains file names that change every build. So the enforced policy ships as a `<meta>` tag generated at build time, which lets inline scripts be allowed by SHA-256 hash. `frame-ancestors` is not allowed in a meta tag, so it is sent as a header from `render.yaml` (`Content-Security-Policy: frame-ancestors 'none'`).

## Exports

| Export | What it does |
|---|---|
| `CspInput` | `{ apiOrigin?: string; scriptHashes: string[] }`. |
| `originOf(url)` | Origin of an absolute http(s) URL, else `undefined` (relative, missing or unparsable). |
| `buildCsp({ apiOrigin, scriptHashes })` | The enforced policy. `script-src` is `'self'`, one `'sha256-...'` per hash, and `https://*.i.posthog.com`. `connect-src` is `'self'`, the API origin if any, and `https://*.i.posthog.com`. `style-src` allows `'unsafe-inline'` (React `style` attributes) and `https://fonts.googleapis.com`. `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`. |
| `buildReportOnlyCsp({ apiOrigin })` | Same directives, but `script-src` uses `'unsafe-inline'` instead of hashes. Used for the `Content-Security-Policy-Report-Only` header in `render.yaml`, which cannot carry per-build hashes. It never blocks. It watches for drift while the meta tag enforces. |
| `inlineScripts(html)` | Contents of every attribute-less inline `<script>` block, exactly as the browser hashes them. |

## Who uses it

- `apps/web/vite-csp.ts`: the `cspMeta()` plugin (registered in `vite.config.ts`) hashes the inline scripts of the built `index.html` and inserts the meta tag after `<meta charset>`. `VITE_CSP=off` builds without it; the dev server skips it.
- Tests: `csp.test.ts`, `cspReportOnly.test.ts`, `cspBuild.test.ts`.

## Tests

- `csp.test.ts`: `originOf` (absolute URL, relative or missing); `buildCsp` (locked-down defaults with hashed inline scripts only, no API origin for a relative API path); `inlineScripts` (attribute-less scripts only); the `cspMeta` plugin (meta hashes match the inline scripts, no-op in dev and with `VITE_CSP=off`).
- `cspReportOnly.test.ts`: the `render.yaml` Report-Only header equals the exact built value and never enforces.
- `cspBuild.test.ts`: the built `index.html` covers every inline script with a sha256 hash.

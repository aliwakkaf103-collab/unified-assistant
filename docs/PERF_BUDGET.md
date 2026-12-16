# Performance budget and baseline (web app)

Measured 2026-12-04 ~18:00 (+03) on origin/main `3144ee7e` and the live site. Free tier only; no new libraries.
"Before" numbers are the baseline; nothing was changed in the app, so there is no "after" yet. A change only counts
as an improvement when it is re-measured with the same commands in Re-measure below.

## Baseline

Build (`npm run build`, gzip sizes as printed by Vite):

| File | gzip |
|---|---|
| entry `index-*.js` (React, React DOM, shell, auth screen) | 74.3 KB (react-dom is about 130 KB of the 234 KB raw) |
| `index-*.css` | 9.1 KB |
| Arabic dictionary chunk | 15.5 KB (English 12.9 KB is loaded only for English) |
| largest lazy screen chunk (`KnowledgeAndGovernanceScreens`) | 18.5 KB |
| `dist/` on disk | 716 KB including source-map-free assets |

Login screen on the live site, headless Chrome, 4x CPU slowdown, 1.6 Mbit/s down, 150 ms latency, 390x800, three cold loads:

| Metric | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| TTFB | 179 ms | 166 ms | 182 ms |
| First contentful paint | 1012 ms | 980 ms | 1020 ms |
| Largest contentful paint | 1656 ms | 1492 ms | 1376 ms |
| Layout shift (CLS) | 0.009 | 0.033 | 0.033 |
| Requests / bytes transferred | 9 / 105.7 KB | same as run 1 | same as run 1 |

Static API calls from this machine (6 calls to each endpoint, 18 calls in total): `/readyz` 123-148 ms, `/public/status` 116-143 ms (one 317 ms),
`/auth/session-state` 117-144 ms (one 267 ms). Warm, not a cold start of the sleeping free service.
I could not measure signed-in screens or `/chat`: the qa credentials live only in repo secrets.

## What the numbers say

- The app is already lean: React plus the shell is most of the entry bundle, screens are lazy, the web fonts load
  without blocking first paint (`media="print"` swap in `index.html`), and the dictionary is split by language.
  There is no large win left in bundle size; a rewrite to shave KB would cost more than it gives.
- The biggest transfer on first load is the Arabic font from Google Fonts (one 166 KB woff2 plus a 31 KB one).
  It does not block paint, but it is a third-party host. If Google Fonts is slow or blocked on the owner's network the
  text stays in the system font. That is acceptable. Self-hosting the fonts (Noto is open font license) would remove the dependency but adds
  about 200 KB to the deploy and a CSP `font-src` change, so it is a decision for later, not a quick fix.
- Hashed files under `/assets/` are served `cache-control: public, max-age=0, s-maxage=300`. A repeat visit
  revalidates every file instead of reusing it. A one-year `immutable` header on `/assets/*` would make repeat opens
  skip the network. `render.yaml` headers are ignored on this static site (see `RENDER_HEADERS_STEP.md`), so it is one more
  dashboard header: path `/assets/*`, name `Cache-Control`, value `public, max-age=31536000, immutable`.
  Safe because file names contain a content hash. **Not applied and not live-tested**; it needs the owner or the lead in the
  Render dashboard.
- The slow path users will notice is the free API waking from sleep, not the bundle. The uptime workflow's scheduled
  ping keeps it warm only while that workflow runs.
- Android WebView (Chrome 83) will be slower than these numbers; no emulator timing was taken here.

## Guard against regressions

`node scripts/check-bundle-budget.mjs` (after `npm run build`) fails when a gzip size passes its limit.
Limits, with the measured sizes alongside them:

| Check | Limit | Measured |
|---|---|---|
| initial load | 115 KB | 97.3 KB |
| entry JS | 90 KB | 71.8 KB |
| CSS | 12 KB | 8.8 KB |
| any single lazy chunk | 25 KB | 18 KB |

The Measured sizes here carry no measurement date in this file; they differ slightly from the Baseline table — see Review notes.

The pure check is unit tested in `tests/unit/bundle-budget.test.ts`. Not wired into CI or `npm run build` on purpose, to keep shared files untouched; add
`&& node scripts/check-bundle-budget.mjs` to the `build` script if the lead wants it enforced.

## Re-measure

1. `cd apps/web && npm run build && node scripts/check-bundle-budget.mjs`.
2. Live: Chrome DevTools or Playwright with the same throttling as the baseline above (4x CPU slowdown,
   1.6 Mbit/s down, 150 ms latency, 390x800); read LCP from a `largest-contentful-paint` PerformanceObserver.

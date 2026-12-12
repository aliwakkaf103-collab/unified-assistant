# `apps/web/src/viewportHeight.ts`

Publishes the real visible height from script, because CSS cannot be trusted for it in the Android WebView shell.

## Why (from the file comment)

In the WebView (Chrome 83) the CSS viewport height can resolve to about 0 at layout time while `window.innerHeight` is right (751 px in the recorded case). Then `100vh` computes to 0 and `(max-height: ...)` media queries match on a tall screen. No sizing in the layout may depend on `vh` units or height media queries. This JS value is the source.

## Exports

| Export | What it does |
|---|---|
| `SHORT_VIEWPORT_PX` | `480`. Below this visible height (soft keyboard, split screen) the chat drops its topbar and title row. |
| `applyViewportHeight(doc, win)` | Takes `visualViewport.height` if it is above 0, else `innerHeight`, rounded. Sets `--app-h` (px) and `--vh` (height / 100, a replacement for 1vh) on `<html>`, toggles the class `vh-short` when below 480. Returns the height, or 0 and changes nothing if it is not above 0. |
| `useViewportHeightVars()` | React hook. Runs `applyViewportHeight` at mount, on `resize`, on `orientationchange`, on `visualViewport` resize, and again after 100, 500 and 1500 ms (WebViews often report 0 on first layout). Removes listeners and timers on unmount. |

Use in CSS: `calc(var(--vh, 1vh) * N)` or `var(--app-h)`.

## Who imports it

`App.tsx` (hook called at line 50 at the current main) and `viewportHeight.test.ts`.

## Tests

`viewportHeight.test.ts`, suite "applyViewportHeight": publishes `--app-h` and `--vh` from the real visible height; prefers `visualViewport` and flags short viewports; ignores a zero height.

Related e2e specs: `apps/web/tests/e2e/webview-zero-vh.spec.ts` and `webview-zero-vh-overlays.spec.ts` (files exist; their steps were not read for this page).

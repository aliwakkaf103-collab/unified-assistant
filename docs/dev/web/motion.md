# `apps/web/src/motion.ts`

Reduced-motion helpers for scrolling done from script. The file comment explains why: CSS `scroll-behavior: auto` does not override an explicit `behavior: "smooth"` passed from script, so programmatic scrolls must check the preference themselves.

## Exports

| Export | What it does |
|---|---|
| `prefersReducedMotion()` | `true` when `window.matchMedia("(prefers-reduced-motion: reduce)").matches`. Returns `false` when `window` or `matchMedia` is missing. |
| `scrollBehavior()` | `"auto"` when reduced motion is preferred, else `"smooth"`. |

## Who imports it

Only `screens/ConversationsScreen.tsx`: `box.scrollTo({ top: box.scrollHeight, behavior: scrollBehavior() })` (line 1050 at the current main).

## Tests

None found. A text search of `src/` for `prefersReducedMotion` and `scrollBehavior` finds no test file.

# flexGap

Developer page for `apps/web/src/compat/flexGap.ts` (112 lines at base `0ac4617a`). A margin-based fallback for flexbox `gap` in Chrome older than 84, which includes the Android WebView 83 used on the emulator (header comment, lines 1-8).

## Why

Those engines keep `gap` in the computed style but ignore it when laying out, so rows and columns that rely on it collapse. When a real layout test shows flex gap is ignored, this file adds the same spacing as logical margins on the children. Modern browsers run none of the sweep code.

## Exports

| Export | Line | Behaviour |
| --- | --- | --- |
| `GapPlan` (type) | 9 | list of `{ side, value, skipFirst }`; sides are logical: `inline-start`, `inline-end`, `block-start`, `block-end` |
| `gapPlan(flexDirection, flexWrap, columnGapPx, rowGapPx)` | 12 | pure: which margins a flex container needs |
| `flexGapSupported(doc = document)` | 37 | builds a hidden column flex box with two 1 px children and `row-gap:1px`; supported if its `offsetHeight` is 3 |
| `installFlexGapFallback()` | 91 | install once; returns true if installed, false where gap works or there is no document |

### `gapPlan` rules

- No wrap: only the main-axis gap is used. A row gives each child except the first a margin on `inline-start` (`inline-end` for `row-reverse`); a column uses the row gap on `block-start` (`block-end` for `column-reverse`) (lines 30-33).
- Wrap: every child gets trailing space on both axes, so there is some extra at the edges but never overlap (lines 19-27).
- No gap gives an empty plan.
- Logical sides only, so RTL stays correct.

### Installation (`installFlexGapFallback`)

If `flexGapSupported()` is true it returns false and does nothing. Otherwise it sweeps `document.body`, then watches it with a `MutationObserver` (child list, subtree, and attribute changes on `class` and `style`) and re-sweeps changed nodes after a 60 ms debounce (lines 93-110). `applyTo` (line 64) works on flex containers only; it sets a margin only on a child whose own margin on that side is 0 and not `auto`, so `margin-inline-start: auto` layouts survive (line 78), and marks the child with a `data-fg-done-<side>` attribute so it is not applied twice (lines 57, 75).

## Who calls it

`apps/web/src/main.tsx` line 42: `installFlexGapFallback()` before first paint (see `docs/dev/web/main.md`).

## Tests

`apps/web/src/compat/flexGap.test.ts` covers `gapPlan` only: row, row-reverse, column, wrapping rows, no gap, and logical sides. `flexGapSupported` and the install and observer code are not covered. Behaviour on a real phone is not tested by these tests.

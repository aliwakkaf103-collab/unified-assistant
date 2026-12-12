# `apps/web/src/qaPreview.ts`

Reviewer-only preview switches. They are local to the browser tab: nothing is sent to or stored on the server. Reload without the query string to return to real data.

- `?qa=empty`: usage, audit, tasks, memory, approvals, devices and skills show as empty.
- `?qa=notifs`: adds three sample notifications (a Gmail notice, an Arabic task notice, a backup notice) in front of the real ones.

## Exports

| Export | What it does |
|---|---|
| `QaMode` | `"empty" \| "notifs" \| null`. |
| `qaMode(search?)` | Reads the `qa` query parameter from `search` (default `window.location.search`). Any value other than the two above gives `null`. |
| `QA_NOTIFICATIONS` | The three sample notification rows (ids `qa-n1` to `qa-n3`). |
| `qaItems(kind, items, mode = qaMode())` | In `empty` mode returns `[]` for the kinds `usage`, `audits`, `tasks`, `memories`, `approvals`, `devices`, `skills`. In `notifs` mode returns `[...QA_NOTIFICATIONS, ...items]` for kind `notifications`. Otherwise returns `items` unchanged. |

## Who imports it

`App.tsx` (`qaItems`, `qaMode`), which wraps the loaded lists, for example `qaItems("tasks", d.items)` and `qaItems("memories", d.items)`. `App.tsx` line 497 shows a `StateBanner` with the key `qaPreviewBanner` while a mode is active.

## Tests

`qaPreview.test.ts`: only the two documented modes are recognised; real data is untouched with no mode; empty mode blanks only the listed kinds; notifs mode prepends samples to notifications only.

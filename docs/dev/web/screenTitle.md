# `apps/web/src/screenTitle.ts`

Maps each screen id to the translation key of its title, and builds the browser tab / PWA title.

## Exports

| Export | What it does |
|---|---|
| `SCREEN_TITLE_KEY` | `Record<ScreenId, TranslationKey>` for all 19 screens, for example `conversations: "navConversations"`, `history: "navChatHistory"`, `soc: "navSoc"`. |
| `screenTitleKeyFor(id)` | Looks up `SCREEN_TITLE_KEY[id]`. |
| `documentTitleFor(authenticated, screen, t)` | Signed out: `A30 — <appShortTitle>`. Signed in: `<screen title> · A30`. |

`ScreenId` comes from `components/chrome.tsx`. Because the record is typed on `ScreenId`, adding a screen id without a title key fails `tsc`.

## Who imports it

- `App.tsx`: `documentTitleFor` sets `document.title` in an effect on `[authenticated, screen, t]` (line 294); `SCREEN_TITLE_KEY` is also used at line 451.
- `wave8/CommandPalette.tsx`: `SCREEN_TITLE_KEY[id]` gives the label of each "go to" entry.

The `/status` page and the 404 screen are outside this file: they set their own titles (`wave8/StatusPage.tsx`, `wave8/ErrorScreens.tsx`).

## Tests

None found for this file. A text search of `src/` for `documentTitleFor` and `SCREEN_TITLE_KEY` finds only the importers above.

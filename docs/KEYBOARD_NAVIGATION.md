# Keyboard navigation (W10)

## Sidebar (`SidebarNav`)
- Every item is a native `<button>`; all are Tab stops (no roving tabindex), so Tab / Shift+Tab walk the items in DOM order.
- ArrowDown / ArrowUp move focus to the next / previous item and wrap at the ends. Home / End jump to the first / last item.
- Enter or Space activates the focused item (native button behaviour). Ctrl/Alt/Meta + arrows are ignored.
- Mobile drawer: focus is trapped while open, Tab wraps, focus returns to the menu button on close (`useFocusTrap`).
- Logic: `nextNavIndex` in `apps/web/src/components/keys.ts`; tests: `apps/web/tests/unit/sidebar-keyboard-nav.test.tsx`.

## Command palette (قائمة الأوامر)
- Open with Ctrl+K (Cmd+K on macOS) on any screen; the same shortcut toggles it closed. There is no visible opener button — the palette is keyboard-only. The string `w8PaletteOpen` ("افتح قائمة الأوامر") exists in `translations.ts` but no component renders it.
- While a chat search box has focus, Ctrl/Cmd+K stays with chat search; Ctrl/Cmd+Shift+K always opens the palette.
- Type to filter commands by their visible label (case-insensitive substring match); an empty query shows every command. The dialog is labelled with the palette title (`w8PaletteTitle`, "روح على") and shows the hint `w8PaletteHint` ("Enter للفتح، Esc للإغلاق").
- ArrowDown / ArrowUp move the active command and wrap at the ends. Enter runs the active command; Esc closes the palette. Typing a query resets the active item to the first match.
- Focus is trapped while open and moves to the input; on close it returns to the element that had focus when the palette opened (`useFocusTrap`). During IME composition, Enter confirms the candidate text instead of running a command; Esc still closes the palette even mid-composition, because `useFocusTrap` has no composition guard (unlike `isEscapeDismiss` in `keys.ts`).
- Logic: `isPaletteKey` and `CommandPalette` in `apps/web/src/wave8/CommandPalette.tsx` (Wave 8).

## Data tables
- Tables are native `<table>` with `<th scope="col">`; they are not a grid widget. Arrow keys are not intercepted, so they scroll the `.table-wrap` container as the browser does.
- Tab moves through the interactive controls inside rows (buttons, links) in DOM order. Table cells themselves are not tab stops.

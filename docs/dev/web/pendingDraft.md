# pendingDraft

Developer page for `apps/web/src/foundry/pendingDraft.ts` (20 lines at base `0ac4617a`). A one-slot, in-memory handoff of a skill draft from the chat screen to the foundry panel.

## Exports

- `FromChatDraft` (line 1): `{ name, manifest, validation_errors[], dropped_tools[], source? }`. It is a server-built draft.
- `setPendingDraft(d)` (line 12): stores the draft in a module variable (`pending`, line 9); `null` clears it.
- `takePendingDraft()` (line 16): returns the draft and clears it, so a draft can be read once.

The draft lives in memory only and is never saved (comment, line 11). A page reload loses it.

## Who uses it

- Writer: `apps/web/src/screens/ConversationsScreen.tsx` imports `FromChatDraft, setPendingDraft` (line 27) and calls `setPendingDraft(d)` (line 405) after `POST /skills/from-conversation` for the "make this a skill" action.
- Reader: `apps/web/src/foundry/SkillFoundryPanel.tsx` calls `takePendingDraft()` once on mount (line 41), then fills the form and shows `sfFromChat` plus `sfDroppedTools` when tools were dropped. Nothing is saved until the user saves.

## Tests

`apps/web/src/foundry/pendingDraft.test.ts`: "hands a draft over exactly once" (a second take returns null) and "has AR and EN copy for the chat button".

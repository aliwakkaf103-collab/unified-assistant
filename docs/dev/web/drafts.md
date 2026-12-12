# `apps/web/src/drafts.ts`

Composer drafts in `localStorage`, scoped to the signed-in user id, so another account on the same browser never sees them.

## Storage keys

- Prefix `a30_conv_draft_`. Scoped keys are `a30_conv_draft_u_<userId>_<conversationId or "new">`.
- `a30_draft_last_user` remembers the last user id that signed in on this browser.
- With no known user (scope empty) nothing is read or written.

## Exports

| Export | What it does |
|---|---|
| `setDraftScope(userId)` | Sets the scope (non-alphanumeric, non-dash characters are stripped). If the previous user id differs from the new one, every draft key outside the new user's scope is removed. Same user returning keeps their drafts. |
| `readDraft(id)` | Returns the stored text, or `""`. |
| `writeDraft(id, text)` | Stores `text`; an empty or whitespace-only text removes the key. |
| `removeDraft(id)` | Removes only this user's key for that conversation. |
| `purgeDrafts(keepScoped = false)` | `true`: removes only old unscoped keys (done once at startup). `false`: removes every draft key (explicit wipe, for example logout from all devices). |
| `DRAFT_AUTOSAVE_MS` | `400`. Debounce for writing while typing (W22). |
| `attachDraftFlush(get)` | Writes the latest `{id, text}` on `pagehide` and when `visibilityState` becomes `hidden`. Returns a function that detaches both listeners. |

## Rules in the file comments

- Logout and session expiry keep the user's drafts, so the same user finds the text on the next sign-in (B117).
- A different account signing in wipes the previous account's drafts.
- Storage errors are swallowed: drafts simply do not persist.

## Who imports it

- `App.tsx`: `purgeDrafts`, `setDraftScope`.
- `screens/ConversationsScreen.tsx`: `readDraft`, `writeDraft`, `removeDraft`, `attachDraftFlush`, `DRAFT_AUTOSAVE_MS`.

## Tests

`drafts.test.ts`:
- "drafts are scoped per account": same account keeps its draft, a different account starts empty, legacy unscoped keys are never adopted, startup purge keeps scoped drafts, no user means nothing read or written, `removeDraft` clears only this account's key.
- "W22 autosave flush": writes on pagehide and when hidden, and detaches.
- "B117: drafts survive logout and session expiry": logout keeps the draft, session expiry leaves it, a different account wipes the previous drafts, explicit purge removes everything.

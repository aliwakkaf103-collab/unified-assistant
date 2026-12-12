# foundryUtils

Developer page for `apps/web/src/foundry/foundryUtils.ts` (67 lines at base `0ac4617a`). Types and helpers for the skill foundry panel.

## Exports

| Export | Line | Behaviour |
| --- | --- | --- |
| `SAFE_TOOLS` | 3 | the only tools the panel offers: `knowledge_search`, `document_reader`, `calculator` |
| `FoundryError` | 5 | `{ code, field, message, items }` as the validator returns it |
| `PlanStep`, `Plan` | 6-16 | dry-run result: steps with `tool`, `side_effect`, `status`; `errors`; `egress` (`host`, `allowed`); `budget_max_cost_usd`; `timeout_s`; `adapter_ready` |
| `errorText(t, e)` | 37 | looks up the translation key for `e.code` and fills `{items}` (joined with ", ") and `{field}` |
| `stepStatusKey(s)` | 48 | maps `ok`, `unknown_tool`, `not_in_allowed_tools`, `side_effect_blocked` to `sfStep*` keys; anything else becomes `sfStepUnknown` |
| `parseManifest(text)` | 50 | JSON.parse that returns the value only if it is a plain object, else null |
| `sha256Hex(text)` | 60 | SHA-256 hex via WebCrypto; where WebCrypto is missing it returns `len<N>` padded with zeros to 8 chars, because the API needs 8 or more |

### Error codes

`ERROR_KEYS` (line 19) maps 15 server codes to `sfErr<CODE>` keys: `BAD_JSON`, `NOT_OBJECT`, `MISSING_KEYS`, `PERMISSIONS_TYPE`, `FORBIDDEN_PERMISSIONS`, `TOOLS_TYPE`, `UNKNOWN_TOOLS`, `BAD_TIMEOUT`, `EXEC_POLICY_TYPE`, `HOST_FS`, `DOCKER_SOCKET`, `BAD_EGRESS`, `BAD_STEPS`, `BUDGET_TYPE`, `BAD_COST`. An unknown code uses `sfErrUNKNOWN`, never raw English (comment on line 18). To add a code, add the key to both languages in `translations.ts` and a row here.

## Who imports it

`apps/web/src/foundry/SkillFoundryPanel.tsx` line 7 (`FoundryError`, `Plan`, `SAFE_TOOLS`, `errorText`, `parseManifest`, `sha256Hex`, `stepStatusKey`). It imports the `TranslationKey` type from `../i18n/translations`.

## Tests

`apps/web/src/foundry/foundry.test.tsx` (lines 22, 43-58): every server code renders in both languages, `parseManifest` accepts only objects, `sha256Hex` gives 64 hex chars, unknown step status falls back. The WebCrypto-missing fallback is not tested.

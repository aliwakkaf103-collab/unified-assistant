# foundry/SkillFoundryPanel

Developer page for `apps/web/src/foundry/SkillFoundryPanel.tsx` (309 lines at base `0ac4617a`). The guided editor for skill manifests with version history. Do not confuse it with `apps/web/src/screens/SkillFoundryPanel.tsx` (the template gallery, documented in `docs/dev/screens/SkillFoundryPanel.md`). Both export a component named `SkillFoundryPanel`; `KnowledgeAndGovernanceScreens.tsx` imports the screens one under that name (line 11) and this one as `SkillVersionsPanel` (line 632).

## Export

`SkillFoundryPanel({ skills, onReload })` (line 21). `skills` is the list of existing skills; `onReload` refreshes it.

## Flow (header comment, lines 15-17)

Describe, review the manifest, save, dry-run, test, publish. Then history, diff and rollback.

| Step | Button | Call |
| --- | --- | --- |
| Build a draft | `sfBuild` (needs a name of 2+ chars) | `POST /skills/draft` with `name`, `description`, `wanted_tools` (line 73) |
| Validate | `sfValidate` | `POST /skills/validate` with the parsed manifest (line 94). Bad JSON is reported locally as code `BAD_JSON` without a call (lines 89-93, before the call) |
| Save | `sfSaveDraft` / `sfUpdateDraft` | validates first; a new skill is `POST /skills` with a SHA-256 checksum and `risk_level: "low"` (line 110), an existing one `PATCH /skills/{id}` (line 105) |
| Open existing | skill name buttons | `GET /skills/{id}` then `GET /skills/{id}/history` (lines 124, 64) |
| Dry-run | `sfDryRun` | `POST /skills/{id}/dry-run`; returns a plan, nothing executes (line 139) |
| Test | `sfRunTest`, enabled when status is `draft`, `tested` or `rejected` (line 174) | `POST /skills/{id}/test` |
| Publish | `sfPublish`, enabled when status is `tested` or `approved` (line 175) | `POST /skills/{id}/publish`, reply `version_no` |
| Compare | `sfCompare` | `GET /skills/{id}/diff?from=&to=` (line 161) |
| Restore | `sfRestore` / `sfRollbackPrev`, behind a `ConfirmDialog` (line 298) | `POST /skills/{id}/rollback` with optional `to_version` (line 167) |

The tool checkboxes come from `SAFE_TOOLS` in `foundryUtils.ts`; the default selection is `knowledge_search` (line 23). Editing a saved manifest resets approval on the server; the panel says so after saving (`sfSaved`, line 107) and beside the status badge for a saved non-draft skill (`sfEditResets`, line 221).

The dry-run plan view shows the plan badge, a "not executed" note with the adapter on or off, each step with its status through `stepStatusKey`, a denied-egress line, coded errors through `errorText`, and the budget (USD) and timeout (seconds).

### Prefill from chat

On mount the panel calls `takePendingDraft()` (line 41). If the chat screen left a draft, the form fills from it and a message says it came from chat, listing any dropped tools. Nothing is saved until the user presses save (see `pendingDraft.md`).

## Server side

Cited routes at base `0ac4617a`: `POST /api/v1/skills/{skill_id}/test` and `/publish` (`apps/api/app/main.py` lines 5166 and 5189); dry-run, diff and rollback in `apps/api/app/skill_versions.py` (lines 103, 142, 166). Skill execution itself is switched off in production on purpose (`featureAvailability.skillRun`, see `docs/dev/web/featureAvailability.md`).

## Tests

`apps/web/src/foundry/foundry.test.tsx`: identical `sf*` keys in both languages and none empty, every server error code renders localized text with items filled, Arabic placeholders preserved, `parseManifest`, hash length, unknown step status, step 1 renders with no manifest, history or dry-run controls before a draft exists, existing skills are listed. The save, publish, diff and rollback calls are not covered by a test.

Arabic wording pinned in `arCopy.test.ts`: `sfStep2` has no Latin letters, `sfErrDOCKER_SOCKET` keeps only "Docker" in Latin, `sfSaved` contains "موافقة سابقة", `sfEditResets` contains "يُوافَق عليها" (lines 18-26 and 102-103).

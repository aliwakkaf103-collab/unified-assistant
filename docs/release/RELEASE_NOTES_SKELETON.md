# Release notes template (v0.1-rc1 facts filled in)

Status: skeleton, 2026-12-05. Sections are empty slots for the next release. The v0.1-rc1 rows are copied from [V0_1_RC1_RELEASE_NOTES_DRAFT.md](V0_1_RC1_RELEASE_NOTES_DRAFT.md) and nothing is added to them. Version number, date and final counts stay blank until the owner and lead fill them. For the v1 outline see [V1_RELEASE_NOTES_SKELETON.md](V1_RELEASE_NOTES_SKELETON.md).

Rule for every row: one claim, one source. A row without a source does not belong here.

## Version

- Version: `____`
- Date: `____`
- Base commit: `____`

## Added

| Item | Source |
|---|---|
| Simpler header and drawer, nested chat history, single Share menu for transcript export | [CHANGELOG_since_53d68ff8.md](CHANGELOG_since_53d68ff8.md) |
| "Soon" badges instead of dead buttons | [CHANGELOG_since_53d68ff8.md](CHANGELOG_since_53d68ff8.md) |
| Automatic chat title once a conversation has 5 messages (`FIRST_TITLE_AT = 5`) | `apps/api/app/auto_title.py` |
| Update dialog that forces a refresh when a new build is live | [CHANGELOG_since_53d68ff8.md](CHANGELOG_since_53d68ff8.md) |
| `____` | `____` |

## Changed

| Item | Source |
|---|---|
| `____` | `____` |

## Fixed

| Item | Source |
|---|---|
| `____` | `____` |

## Works, with evidence

Evidence for each line is in [V0_1_WORKS_AND_OFF_AR.md](V0_1_WORKS_AND_OFF_AR.md) and `AI_STATE.md`.

- Email login, chat, memory save and delete, upload with progress, offline banner, draft autosave.
- Tenant isolation: two disposable accounts, zero overlap (`AI_STATE.md`, 2026-12-03).
- Encrypted backup with one successful restore (`AI_STATE.md`, 2026-12-03).

## Known limits

Full list: [V0_1_KNOWN_LIMITS.md](V0_1_KNOWN_LIMITS.md). Off on purpose or not proven in v0.1-rc1:

- Monitors, the agent supervisor and skill execution are off in production.
- Google sign-in inside the app is hidden. Completing it in the browser is untested.
- Phone commands: server side only.
- Anything on a real phone. Tested on emulator Android 11 with WebView 83 only.

## Not tested

State here what no live test covers. Nothing moves out of this list without a live probe on the deployed build.

- Real-phone behaviour (see above).
- `____`

## Open decisions

- Arabic wording review: 594 strings in [../AR_REVIEW.md](../AR_REVIEW.md) (591 new, 3 changed).
- ADR-0002 role migration.
- Archive move of old zips.

## Upgrade and rollback

- Deploys are triggered by the lead only.
- Rollback: [../OPERATIONS_RUNBOOK.md](../OPERATIONS_RUNBOOK.md) section 3 ("Roll back to a previous deploy") and [../ROLLBACK_REHEARSAL.md](../ROLLBACK_REHEARSAL.md).

## Before publishing

1. The owner runs the 14-step phone test ([V0_1_PHONE_TEST_AR.md](V0_1_PHONE_TEST_AR.md)) and reports.
2. A smoke run on current main passes.
3. Privacy page corrected.
4. A changelog entry is added to the in-app "what's new".

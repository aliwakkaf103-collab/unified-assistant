# SkillFoundryPanel

Developer page for `apps/web/src/screens/SkillFoundryPanel.tsx` — the skill-templates
gallery panel: pick a free read-only skill template, run it on the free model, and
see the run history. Base commit `64bee44`.

Source files read for this page (base `64bee44`):

- `apps/web/src/screens/SkillFoundryPanel.tsx` — the panel (exports `SkillFoundryPanel`,
  `QuotaLine`, `RunHistoryList`, and the `Quota`, `SkillTemplate`, `SkillRun` types)
- `apps/web/src/screens/skillFoundryCopy.ts` — all UI copy for the panel
  (`SKILL_FOUNDRY_COPY`, `failureReasonLabel`, `statusLabel`)
- `apps/web/src/screens/skillFoundry.test.tsx` — tests for the panel and its copy
- `apps/web/src/i18n/translations.ts` — checked for keys the panel uses (see below)

## What the screen shows

`SkillFoundryPanel({ soon = false })` renders, top to bottom:

1. **Gallery heading** — `galleryTitle` plus a `SoonTag` when the `soon` prop is set.
   Under it, `galleryNote` ("Free, read-only templates. They run on the free model
   and never send or save anything.").
2. **Quota line** — `QuotaLine` shows `{quotaLabel}: {used}/{limit}` when a quota was
   loaded, and renders nothing when `quota` is `null`.
3. **Template buttons** — one `Button` per template from `GET /skill-templates`,
   labelled with the template's own `name_ar` / `name_en` (from the server, not from
   translations). The selected template is the `primary` variant, the rest
   `secondary`; each button's `title` is the template's `description_ar` /
   `description_en`. All buttons are disabled while `soon` is true. Selecting a
   template clears any previous result/error.
4. **Input + run** — shown only once a template is selected: the template
   description, a `textarea` (5 rows, `maxLength` = the template's
   `max_input_chars`, `aria-label` = `inputLabel`, placeholder = the template's
   `input_hint_ar` / `input_hint_en`), and a `run` button. The run button is
   disabled while `soon` is true, while the text is empty/blank, or while
   `quota.remaining <= 0`.
5. **Result / error** — after a run: a completed run with output shows `resultTitle`
   and the output in a `<pre>`; a failed run shows a `StateBanner` with
   `reasonLabel` + `failureReasonLabel(lang, result.error)`. A thrown error shows a
   `StateBanner`; when the thrown error is an `ApiClientError` with code
   `QUOTA_EXCEEDED` the message is `quotaReached`, otherwise `friendlyError(err)`.
   When `quota.remaining <= 0` an info `StateBanner` with `quotaReached` is shown.
6. **Run history** — `historyTitle`, a `refresh` button that reloads the history,
   and `RunHistoryList`: `historyEmpty` when there are no runs, otherwise one row
   per run with the template name (or the run's own `skill_name` when its
   `template_key` matches no template), a status `Badge` (`completed` = success,
   `failed` = danger, `running` = warning, anything else = neutral), the formatted
   creation time (`formatDateTime`) and duration in `ms`, the failure reason
   (`reasonLabel` + `failureReasonLabel`) for failed runs with an `error_detail`,
   the `inputPreview` when present, and for completed runs the output inside a
   collapsible `<details>` under `resultTitle`.

On mount the panel loads templates (`GET /skill-templates`) and history
(`GET /skill-runs?limit=20`) in parallel. A template-load failure sets `loadError`
and shows `loadFailed` in an error `StateBanner`; a history-load failure on mount
is silently ignored. After every run attempt (success or thrown error) the history
is reloaded.

## Types

```ts
export type Quota = { limit: number; used: number; remaining: number; resets_at: string };
export type SkillTemplate = {
  key: string;
  name_en: string; name_ar: string;
  description_en: string; description_ar: string;
  input_hint_en: string; input_hint_ar: string;
  max_input_chars: number;
};
export type SkillRun = {
  id: string;
  template_key: string | null;
  skill_name: string;
  status: string;
  error_detail: string | null;
  duration_ms: number;
  created_at: string;
  input_preview: string;
  output_text: string;
};
```

## API calls

All calls go through `apiFetch` from `../api/client`. No other endpoints are used
by this file.

| Call | When | Response used |
| --- | --- | --- |
| `GET /skill-templates` | on mount | `{ items: SkillTemplate[]; quota: Quota }` — sets the template list and quota |
| `GET /skill-runs?limit=20` | on mount and after every run, and on `refresh` | `{ items: SkillRun[]; quota: Quota }` — sets the run list and quota |
| `POST /skill-templates/${tpl.key}/run` with body `{ input: text }` | run button | `{ status: string; output: string \| null; error: string \| null; quota: Quota }` — sets the result and quota |

Backend behaviour of these endpoints (statuses, quota enforcement, run execution)
was not read for this page — see "not verified" below.

## Translation keys

**This file uses no keys from `apps/web/src/i18n/translations.ts` directly.** It
imports only the `Lang` type from that file and gets its language from `useI18n()`
(`../i18n/I18nContext`). All of the panel's UI copy lives in
`apps/web/src/screens/skillFoundryCopy.ts` as `SKILL_FOUNDRY_COPY`, a
`Record<Lang, Record<string, string>>` with the same 22 keys in Arabic and English:

| Key | English value |
| --- | --- |
| `galleryTitle` | Skill templates |
| `galleryNote` | Free, read-only templates. They run on the free model and never send or save anything. |
| `quotaLabel` | Runs today |
| `quotaReached` | You reached the daily skill run limit. It resets at midnight UTC. |
| `run` | Run |
| `running` | Running... |
| `inputLabel` | Text |
| `resultTitle` | Result |
| `historyTitle` | Run history |
| `historyEmpty` | No runs yet. |
| `refresh` | Refresh |
| `loadFailed` | Could not load the templates. |
| `statusCompleted` | Succeeded |
| `statusFailed` | Failed |
| `statusRunning` | Running |
| `reasonLabel` | Failure reason |
| `reasonLlmUnavailable` | The free model is unavailable right now. Try again later. |
| `reasonLlmNotFree` | No free model is configured for this service. |
| `reasonEmptyOutput` | The model returned no result. |
| `inputPreview` | Input |
| `ms` | ms |

(Arabic values are in `skillFoundryCopy.ts`; the file itself notes the Arabic
strings are plain MSA placeholders and that Levantine/MSA wording needs the owner's
review.)

How the copy helpers work (`skillFoundryCopy.ts`):

- `statusLabel(lang, status)` maps `completed` / `failed` / `running` to
  `statusCompleted` / `statusFailed` / `statusRunning`; any other status is shown
  as-is.
- `failureReasonLabel(lang, code)` maps the backend failure codes
  `llm_unavailable`, `llm_not_free`, `empty_output` to `reasonLlmUnavailable`,
  `reasonLlmNotFree`, `reasonEmptyOutput`; any other text (e.g. sandbox errors) is
  shown exactly as the server wrote it; `null` / `undefined` gives `""`.

Notes:

- The `running` copy key is defined in `SKILL_FOUNDRY_COPY` but is **not used** by
  `SkillFoundryPanel.tsx` — the panel has no in-progress state (the word
  `running` in the panel file is only the status string in the `TONE` map).
- `translations.ts` does contain skill-foundry keys (`sfTitle`, `sfStep1`,
  `sfStep2`, `sfStep3`, `sfBuild`, `sfDryRun`, `sfPublish`, `sfErr*`, and others,
  plus `skillRunHistory` / `skillRunsEmpty`), but **none of them are used by this
  panel** — they belong to the skill-builder / draft flow, not to this gallery
  panel. Which file consumes them was not verified for this page.
- Template names, descriptions and input hints are server data
  (`name_en` / `name_ar`, etc. on `SkillTemplate`), not translation keys.

## Tests

`apps/web/src/screens/skillFoundry.test.tsx` (vitest, `renderToStaticMarkup`,
`I18nProvider`) covers this panel. No other test file for this screen was found in
`apps/web/src/screens/` at base `64bee44` (directory listing checked; the only
skill-foundry test file is `skillFoundry.test.tsx`).

- **"skill foundry copy"** — `SKILL_FOUNDRY_COPY.ar` and `.en` have the same keys
  and no empty values; `failureReasonLabel` localizes all three backend codes
  (`llm_unavailable`, `llm_not_free`, `empty_output`) in both languages, passes
  unknown text through unchanged, returns `""` for `null`; `statusLabel`
  localizes `failed` and passes unknown statuses through.
- **"RunHistoryList"** — shows the failure reason for a failed run and the result
  for a completed one; renders Arabic template names and the empty state
  ("No runs yet."); escapes model output and input previews (no `<img>` /
  `<script>` in the rendered markup).
- **"QuotaLine and panel shell"** — shows `used/limit` (`4/30`) and renders
  nothing when quota is `null`; renders the gallery shell before data loads and
  the default language is Arabic (expects `سجل التشغيل` in the markup).

The test file was read, not run — whether the tests pass was not verified for
this page.

## Not verified

- Whether `skillFoundry.test.tsx` passes (read, not run).
- Backend behaviour of `GET /skill-templates`, `GET /skill-runs` and
  `POST /skill-templates/:key/run` (only the client-side calls in the panel were
  read).
- Which screen mounts `SkillFoundryPanel` and with what `soon` value.
- Which file consumes the `sf*` / `skillRunHistory` keys in `translations.ts`.

# KnowledgeScreen — developer page

Source: `apps/web/src/screens/KnowledgeScreen.tsx` (182 lines, base `64bee44`).
It exports one component, `KnowledgeScreen`. Per the file's own header comment,
it was split out of `KnowledgeAndGovernanceScreens` so the Documents screen
(upload code) loads as its own chunk. The screen is the "Documents & Search"
screen: it lists a project's documents, uploads new ones, searches the
knowledge base, and deletes documents.

## Props

`KnowledgeScreen({ projectId, documents, onReload, loading = false })`:

| Prop | Type | Meaning |
| --- | --- | --- |
| `projectId` | `string` | The active project. When it is empty, upload and search are disabled and an info banner is shown. |
| `documents` | `Record<string, unknown>[]` | The document list, passed in by the parent. This screen does **not** fetch the list itself. |
| `onReload` | `() => Promise<void>` | Called after a successful upload and after a successful delete, to refresh the list. |
| `loading` | `boolean` (default `false`) | When true and the list is empty, a skeleton list is shown instead of the empty state. |

When `projectId` changes, a `useEffect` resets the local state: search query
and results are cleared, any pending delete confirmation, error, failed
upload, and failed-search flags are cleared, any in-flight upload is
cancelled, and upload progress is cleared.

## What the screen shows

All content sits in one `Card` titled with `t("navKnowledge")`, inside a
column with a 16px gap:

- **Error banner** — a `StateBanner` (`tone="error"`) appears when `error` is
  set. Its retry button re-runs the action behind the latest failure: the
  failed upload's `File` (no re-picking needed) or the failed search (the
  query text is kept in the input). It has no retry action for other failures.
- **No-project banner** — when `projectId` is empty, a `StateBanner`
  (`tone="info"`) shows `t("selectProjectFirst")`.
- **Upload block** — label `t("uploadDocTitle")`, a visually hidden file
  input (`accept={ATTACH_ACCEPT}`, `aria-label={t("uploadDocTitle")}`) opened
  by a secondary button labelled `t("chooseFileBtn")`, and a hint line
  `t("uploadDocFormats")`. The input and button are disabled without a
  `projectId`. Picking the same file again after a failure or a delete still
  fires `onChange`, because the handler resets `input.value = ""` first.
- **Upload progress (W28)** — while an upload runs, a `role="status"` row
  shows `t("uploadingFile")` with `{name}` replaced by the file name, a
  `<progress>` bar, the percentage, and a cancel button (`t("cancel")`) that
  calls the stored cancel handle. Cancelling raises `UploadCancelledError`,
  which is swallowed silently: no error banner and no failed-upload retry.
- **Search form** — an input (`aria-label` and placeholder both
  `t("search")`) and a submit button (`t("search")`), disabled without a
  `projectId`. Submission goes through
  `guardedSubmit("kg:handleSearch:2", handleSearch)` (double-submit guard).
- **Search results** — one block per result, keyed by `r.document_id ??
  r.id ?? r.filename ?? r.subject` (index only as a last resort). Each shows
  a `Badge` with `t("sourceDoc")` for `source_type === "document"`,
  `t("sourceMemory")` for `"memory"`, or the raw `source_type` otherwise; a
  warning-tone `Badge` with `t("untrustedBadge")`; the file name or subject in
  bold; and the `snippet` in secondary text.
- **Document list** — one row per document, keyed by `d.id`: the file name in
  bold, a status `Badge` (see below) with the progress percentage
  (`d.progress_pct ?? 0`), and a danger `Button` labelled `t("delete")`
  (with `aria-label` "`t("delete")`: {filename}") that opens the delete
  confirmation. When the list is empty and `loading` is true, a
  `SkeletonList` is shown; when empty and not loading, an `EmptyState` with
  `t("emptyDocuments")` and an action labelled `t("chooseFileBtn")` that opens
  the file picker (disabled without a `projectId`).
- **Delete confirmation** — a `ConfirmDialog` with title
  `t("confirmSensitiveTitle")`, message `t("confirmDeleteMsg")`, confirm label
  `t("confirm")`, and cancel label `t("cancel")`. Confirming deletes and then
  calls `onReload()`; a failed delete shows the error via `friendlyError`
  and still closes the dialog.

## Document status labels

`DOC_STATUS_KEYS` maps a document's `status` string to a translation key;
any status not in the map falls back to `statusLabel(t, d.status)` from
`../i18n/statusLabel`:

| `status` value | Translation key | Arabic | English |
| --- | --- | --- | --- |
| `indexed` | `docStatusIndexed` | مفهرس | Ready |
| `processing` | `docStatusProcessing` | قيد المعالجة | Processing |
| `failed` | `docStatusFailed` | فشل | Failed |
| `queued` | `docStatusQueued` | في قائمة الانتظار | Queued |
| `uploaded` | `docStatusQueued` (same key as `queued`) | في قائمة الانتظار | Queued |

## API calls

All errors from these calls are shown through `friendlyError(err)` from
`../api/client`.

| Action | Call | Where |
| --- | --- | --- |
| Search | `apiFetch<ApiList>(\`/knowledge/search?query=${encodeURIComponent(query)}&project_id=${encodeURIComponent(projectId)}\`)` in `runSearch()` | `KnowledgeScreen.tsx` |
| Delete document | `apiFetch(\`/documents/${deleteDocId}\`, { method: "DELETE" })` in the `ConfirmDialog` `onConfirm` | `KnowledgeScreen.tsx` |
| Upload document | `uploadDocumentWithProgress(projectId, file, resolveDocMime(file) \|\| file.type \|\| "text/plain", onProgress)` from `../attachments/uploadWithProgress`, in `uploadFile()` | `KnowledgeScreen.tsx` |

Upload validation happens before the upload starts, with the same checks as
the chat attachment path (per the code comment): supported type (extension
fallback for empty browser MIME), not empty, within the 20 MB cap:

- `resolveDocMime(file)` falsy → `t("attachmentUnsupported")`.
- `precheckFile(file, "document")` from `../attachments/attachmentsApi`
  returns `"empty"` → `t("attachmentEmpty")`, anything else truthy →
  `t("attachmentTooLarge")`.

On upload success the screen calls `onReload()`; on failure it keeps the
`File` as `failedUpload` so the error banner's retry can re-run the upload.

## Translation keys

All 23 keys the screen uses were checked in
`apps/web/src/i18n/translations.ts` (1994 lines, base `64bee44`); every key
exists in both the `ar` block (from line 4) and the `en` block (from line
998). `TranslationKey` is defined at line 1994 as
`keyof typeof TRANSLATIONS.ar`.

| Key | Arabic | English |
| --- | --- | --- |
| `attachmentEmpty` | الملف فارغ. اختار ملف فيه محتوى وحاول مرة تانية. | The file is empty |
| `attachmentTooLarge` | الملف أكبر من الحد المسموح | File is larger than the allowed limit |
| `attachmentUnsupported` | هالنوع من الملفات مش مدعوم. جرّب ملف بصيغة تانية. | This file type isn't supported |
| `cancel` | إلغاء | Cancel |
| `chooseFileBtn` | اختر ملف | Choose file |
| `confirm` | تأكيد | Confirm |
| `confirmDeleteMsg` | هل أنت متأكد من حذف هذا العنصر نهائيًا؟ سيتم تسجيل العملية في سجل التدقيق. | Are you sure you want to delete this item? This action is recorded in the audit log. |
| `confirmSensitiveTitle` | تأكيد عملية حساسة | Confirm Sensitive Action |
| `delete` | حذف | Delete |
| `docStatusFailed` | فشل | Failed |
| `docStatusIndexed` | مفهرس | Ready |
| `docStatusProcessing` | قيد المعالجة | Processing |
| `docStatusQueued` | في قائمة الانتظار | Queued |
| `emptyDocuments` | ما في مستندات لسا. ارفع أول ملف. | No documents yet. Upload your first file. |
| `navKnowledge` | المستندات والمعرفة | Documents & Search |
| `retry` | إعادة المحاولة | Retry |
| `search` | بحث | Search |
| `selectProjectFirst` | اختر مشروعًا نشطًا أو أنشئ مشروعًا جديدًا قبل إنشاء المحادثات والمهام. | Select an active project or create one before creating conversations and tasks. |
| `sourceDoc` | مستند | Doc |
| `sourceMemory` | ذاكرة | Memory |
| `untrustedBadge` | محتوى غير موثوق (بيانات فقط) | Untrusted Content (Data Only) |
| `uploadDocFormats` | الصيغ المدعومة: TXT, MD, CSV, PDF, DOCX | Supported formats: TXT, MD, CSV, PDF, DOCX |
| `uploadDocTitle` | رفع وفهرسة مستند | Upload & Index Document |
| `uploadingFile` | جارٍ رفع {name} | Uploading {name} |

## Tests

No test file covering this screen was found in `apps/web/src/screens/` at
base `64bee44`. The directory listing (GitHub tree page for
`apps/web/src/screens/`, read 2026-12-05) contains `KnowledgeScreen.tsx` and
`KnowledgeAndGovernanceScreens.tsx` and no file named
`*Knowledge*test*` or `*knowledge*test*`. Test files do exist in the same
directory for other screens and helpers (for example
`AuthEnterSubmitB018.test.tsx`, `approvalsCard.test.tsx`,
`conversationsA11y.test.tsx`, `guideScreens.test.tsx`,
`lazyScreens.test.tsx`, `memoryBulkDecideWave7.test.tsx`), but none of them
is named for this screen, and whether any of them exercises
`KnowledgeScreen` indirectly was not verified — their contents were not read.

## Not verified

- Which route mounts this screen, and which parent component passes
  `projectId`, `documents`, and `onReload` (the split-out comment points at
  `KnowledgeAndGovernanceScreens`, but that file was not read).
- The HTTP endpoint and request shape used by
  `uploadDocumentWithProgress` (`../attachments/uploadWithProgress` was not
  read); only the call site in this file was checked.
- The contents of `../attachments/attachmentsApi` (`ATTACH_ACCEPT`,
  `precheckFile`, `resolveDocMime`), `../api/client` (`apiFetch`,
  `friendlyError`), `../components/guard` (`guardedSubmit`), and
  `../i18n/statusLabel` beyond what this file shows.
- Runtime behaviour: the screen was not run and no upload, search, or delete
  was exercised against a live backend.
- Whether `guideScreens.test.tsx` or `lazyScreens.test.tsx` (or any other
  test in the directory) covers this screen indirectly.

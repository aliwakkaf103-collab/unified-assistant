# GuideScreens — developer page

Source: `apps/web/src/screens/GuideScreens.tsx` (125 lines, base `64bee44`).
Two exported components in one file: `GuideScreen` (usage guide) and
`SupportScreen` (help & support). Both are Arabic-first, RTL, dark,
phone-first screens (P17 in the file header).

## What the screen shows

### `GuideScreen` — "شرح استخدام التطبيق" (usage guide)

- Renders the Arabic content JSON `apps/web/src/guide/appGuideAr.json`,
  imported as `guideData` and cast to `DATA` (`{ title, updated, note,
  sections }`). The JSON at base `64bee44` has `title` "شرح استخدام
  التطبيق", `updated` "2026-12-05", and 22 sections (see the section list
  below). The screen does **not** render `DATA.title` or `DATA.updated`;
  it renders only `DATA.note` (top paragraph, class `guide-note`).
- A search box (`input[type="search"]`, class `guide-search`) filters
  items live. `matches(item, q)` matches against
  `label + function + note` (lowercased); a section also survives if its
  `title` or `purpose` contains the query. Empty-query state shows all
  sections; while searching, only sections with matching items remain.
- Each section is a `<details class="guide-section">` with a
  `<summary>` showing the section `title` and the item count
  (`guide-summary-count`). The first section is open by default; while
  searching, all visible sections are open. A section `purpose` (when
  non-null) renders as `guide-purpose`.
- Each item renders `label` (bold), `function`, and `note` (when present).
  Items with `status === "soon"` carry a `<span class="soon-badge">`
  with the `soonBadge` key ("قريبًا").
- No matches: a `<p class="guide-empty" role="status">` with the
  `guideNoResults` key. The screen also shows a live total item count
  (`total`, summed over visible sections) to decide the empty state.

Sections in `appGuideAr.json` at base `64bee44` (22 total):

| id | title | items |
| --- | --- | --- |
| `start` | كيف تقرأ هذا الشرح | 3 |
| `top_bar` | الشريط العلوي | 11 |
| `bottom_bar` | الشريط السفلي (على الهاتف) | 4 |
| `drawer` | القائمة الجانبية | 7 |
| `dashboard` | لوحة المعلومات | 11 |
| `chat` | المحادثات (الدردشة) | 17 |
| `history` | سجل المحادثات (قائمة المحادثات) | 5 |
| `tasks` | المهام والتخطيط | 11 |
| `agents` | الوكلاء السبعة | 2 |
| `projects` | إدارة المشاريع | 6 |
| `memory` | الذاكرة طويلة الأمد | 14 |
| `knowledge` | المستندات والمعرفة | 7 |
| `tools_approvals` | الأدوات والموافقات | 5 |
| `budgets` | الميزانيات والتكلفة | 4 |
| `soc` | الأمن الدفاعي (SOC) | 7 |
| `audit` | سجل التدقيق | 2 |
| `notifications` | الإشعارات | 2 |
| `my_space` | مساحتي | 3 |
| `admin` | الأجهزة والتكاملات | 9 |
| `account` | إعدادات الحساب | 3 |
| `preferences` | اللغة والمظهر | 2 |
| `quick_tools` | أدوات سريعة | 4 |

Note the guide JSON itself says (its `note` field, rendered at the top
of the screen): every description comes from the current code (the
`source` field) and from emulator screenshots, and not every button was
tried on a real phone.

### `SupportScreen` — "المساعدة والدعم" (help & support)

- On mount, fetches the contact details once via
  `apiFetch<SupportContact>("/support-contact")` (see "API calls").
  A `live` flag guards `setState` after unmount.
- Renders the `supportIntro` text, then one of three states:
  1. Fetch failed (`failed`): `<p class="support-empty" role="alert">`
     with `supportLoadError`.
  2. Loaded but both `email` and `whatsapp` unset: `support-empty`
     paragraph with `supportUnavailable`, no links.
  3. Loaded with at least one contact: a `support-list` with a
     `mailto:` link for the email and a `https://wa.me/<digits>` link
     for WhatsApp. The WhatsApp digits are stripped of non-digits
     (`replace(/[^0-9]/g, "")`) for the URL, while the displayed value
     keeps the original string from the API. Email and WhatsApp values
     render `dir="ltr"`.
- The contact email/WhatsApp are never hardcoded in the repo; the file
  header cites the owner's rule (2026-12-05) and unset rows are hidden.

## API calls

| Call | Component | Purpose |
| --- | --- | --- |
| `apiFetch<SupportContact>("/support-contact")` (`../api/client`) | `SupportScreen` | Returns `{ email: string \| null, whatsapp: string \| null }`. Single call on mount; on error sets `failed` (no retry). |

`GuideScreen` makes no API call — its content is the bundled
`appGuideAr.json` import.

## Translation keys

All keys are used via `t(...)` from `useI18n()` (`../i18n/I18nContext`)
and exist in `apps/web/src/i18n/translations.ts` (Arabic and English),
verified by grep at base `64bee44`:

| Key | Arabic (`translations.ts:427-433`, `761`) | English (`translations.ts:1425-1431`, `1759`) | Used by |
| --- | --- | --- | --- |
| `guideSearchPlaceholder` | ابحث في الشرح | Search the guide | `GuideScreen` search `placeholder` and `aria-label` |
| `guideNoResults` | لا توجد نتائج مطابقة. | No matching results. | `GuideScreen` empty state |
| `soonBadge` | قريبًا | Soon | `GuideScreen` items with `status === "soon"` |
| `supportIntro` | تواصل معنا إذا واجهت مشكلة أو عندك سؤال. | Contact us if you hit a problem or have a question. | `SupportScreen` intro |
| `supportLoadError` | تعذّر تحميل بيانات التواصل. حاول لاحقًا. | Could not load contact details. Try again later. | `SupportScreen` fetch failure |
| `supportUnavailable` | بيانات التواصل غير مضبوطة بعد. | Contact details are not set up yet. | `SupportScreen` both contacts unset |
| `supportEmail` | البريد الإلكتروني | Email | `SupportScreen` email row label |
| `supportWhatsapp` | واتساب | WhatsApp | `SupportScreen` WhatsApp row label |

Related nav keys (not used by this file, but the screens are reached
through them): `navGuide` ("شرح استخدام التطبيق" / "App usage guide",
`translations.ts:425` / `1423`) and `navSupport` ("المساعدة والدعم" /
"Help & support", `translations.ts:426` / `1424`).

## Tests

`apps/web/src/screens/guideScreens.test.tsx` (48 lines, vitest +
jsdom, `@testing-library/react`, `I18nProvider` wrapper; `apiFetch`
mocked via `vi.mock("../api/client")`).

- `GuideScreen` — "renders collapsible sections and filters by search":
  asserts 22 `details.guide-section` elements render, typing
  `zzzz-no-match-zzzz` leaves 0 sections and shows the `role="status"`
  empty message.
- `GuideScreen` — "marks soon items with the badge": asserts at least
  one `.soon-badge` exists.
- `SupportScreen` — "shows mailto and wa.me links from the endpoint":
  mocks `{ email: "x@example.test", whatsapp: "+1 551 000 1111" }`,
  asserts a `mailto:x@example.test` link and a
  `https://wa.me/15510001111` link, and that `apiFetch` was called with
  `"/support-contact"`.
- `SupportScreen` — "hides unset rows and says so": mocks
  `{ email: null, whatsapp: null }`, asserts a `.support-empty`
  element and no `a.support-link`.

Test run result: not verified — the tests were read, not executed
(no test run in this task).

/**
 * P33: static in-app changelog ("what's new"). One entry per release, newest
 * first. No backend: add an entry here when a release ships.
 * Dates are ISO (YYYY-MM-DD); text is provided in both Arabic and English.
 */
export interface ChangelogEntry {
  id: string;
  date: string;
  title: { ar: string; en: string };
  items: { ar: string; en: string }[];
}

export const CHANGELOG: ChangelogEntry[] = [
  {
    id: "2026-12-03",
    date: "2026-12-03",
    title: { ar: "تحسينات الواجهة والأمان", en: "Interface and safety improvements" },
    items: [
      { ar: "تسميات أوضح في سجل التدقيق والأدوات.", en: "Clearer labels in the audit log and tools." },
      { ar: "تنبيه عند رفض حفظ ذاكرة غير مناسبة.", en: "You are now told when a memory is not saved." },
      { ar: "أرقام غربية موحّدة واتجاه تواريخ صحيح في العربية والإنجليزية.", en: "Consistent Western digits and correct date direction in Arabic and English." },
    ],
  },
];

export function sortedChangelog(entries: ChangelogEntry[] = CHANGELOG): ChangelogEntry[] {
  return [...entries].sort((a, b) => b.date.localeCompare(a.date));
}

export function latestChangelogSummary(lang: "ar" | "en", entries: ChangelogEntry[] = CHANGELOG): string {
  const first = sortedChangelog(entries)[0];
  return first ? `${first.date} · ${first.title[lang]}` : "";
}

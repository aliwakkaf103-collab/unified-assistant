import type { Lang } from "./translations";

function toDate(iso: unknown): Date | null {
  if (iso === null || iso === undefined || iso === "") return null;
  const d = new Date(String(iso));
  return Number.isNaN(d.getTime()) ? null : d;
}

/** Backend timestamps are UTC ISO text. Show them in the viewer's local time and language. Unparseable input is returned unchanged. */
export function formatDateTime(iso: unknown, lang: Lang): string {
  const d = toDate(iso);
  if (!d) return String(iso ?? "");
  return d.toLocaleString(lang === "ar" ? "ar-u-nu-latn" : "en", { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function formatDate(iso: unknown, lang: Lang): string {
  const d = toDate(iso);
  if (!d) return String(iso ?? "");
  return d.toLocaleDateString(lang === "ar" ? "ar-u-nu-latn" : "en", { year: "numeric", month: "short", day: "numeric" });
}

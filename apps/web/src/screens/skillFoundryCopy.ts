import type { Lang } from "../i18n/translations";

// Copy for the skill templates gallery and run history. The Arabic strings are
// plain MSA placeholders: Levantine/MSA wording needs the owner's review.
export const SKILL_FOUNDRY_COPY: Record<Lang, Record<string, string>> = {
  ar: {
    galleryTitle: "قوالب المهارات",
    galleryNote: "قوالب مجانية للقراءة فقط. تعمل على النموذج المجاني ولا ترسل أو تحفظ أي شيء.",
    quotaLabel: "عمليات التشغيل اليوم",
    quotaReached: "وصلت إلى الحد اليومي لتشغيل المهارات. يتجدد الحد عند منتصف الليل بتوقيت UTC.",
    run: "تشغيل",
    running: "جارٍ التشغيل...",
    inputLabel: "النص",
    resultTitle: "النتيجة",
    historyTitle: "سجل التشغيل",
    historyEmpty: "لا توجد عمليات تشغيل بعد.",
    refresh: "تحديث",
    loadFailed: "تعذّر تحميل القوالب.",
    statusCompleted: "نجح",
    statusFailed: "فشل",
    statusRunning: "قيد التشغيل",
    reasonLabel: "سبب الفشل",
    reasonLlmUnavailable: "النموذج المجاني غير متاح الآن. حاول لاحقًا.",
    reasonLlmNotFree: "لا يوجد نموذج مجاني مُهيّأ لهذه الخدمة.",
    reasonEmptyOutput: "لم يُرجع النموذج أي نتيجة.",
    inputPreview: "النص المُدخل",
    ms: "ملي ثانية",
  },
  en: {
    galleryTitle: "Skill templates",
    galleryNote: "Free, read-only templates. They run on the free model and never send or save anything.",
    quotaLabel: "Runs today",
    quotaReached: "You reached the daily skill run limit. It resets at midnight UTC.",
    run: "Run",
    running: "Running...",
    inputLabel: "Text",
    resultTitle: "Result",
    historyTitle: "Run history",
    historyEmpty: "No runs yet.",
    refresh: "Refresh",
    loadFailed: "Could not load the templates.",
    statusCompleted: "Succeeded",
    statusFailed: "Failed",
    statusRunning: "Running",
    reasonLabel: "Failure reason",
    reasonLlmUnavailable: "The free model is unavailable right now. Try again later.",
    reasonLlmNotFree: "No free model is configured for this service.",
    reasonEmptyOutput: "The model returned no result.",
    inputPreview: "Input",
    ms: "ms",
  },
};

const REASON_KEYS: Record<string, string> = {
  llm_unavailable: "reasonLlmUnavailable",
  llm_not_free: "reasonLlmNotFree",
  empty_output: "reasonEmptyOutput",
};

/** Known template failure codes get localized copy; anything else (sandbox errors) is shown as the server wrote it. */
export function failureReasonLabel(lang: Lang, code: string | null | undefined): string {
  if (!code) return "";
  const key = REASON_KEYS[code];
  return key ? SKILL_FOUNDRY_COPY[lang][key] : code;
}

export function statusLabel(lang: Lang, status: string): string {
  const key = { completed: "statusCompleted", failed: "statusFailed", running: "statusRunning" }[status];
  return key ? SKILL_FOUNDRY_COPY[lang][key] : status;
}

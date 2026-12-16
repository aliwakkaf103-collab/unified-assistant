import type { Lang } from "./translations";

// Approval action_type values the API really produces: task intent types
// (packages/domain/domain/intent.py) and "soc." + an incident response type
// (packages/contracts IncidentResponseProposeRequest). Unknown values show raw.
const LABELS: Record<string, { ar: string; en: string }> = {
  security_audit: { ar: "تدقيق أمني", en: "Security audit" },
  code: { ar: "برمجة", en: "Coding" },
  research: { ar: "بحث", en: "Research" },
  communication: { ar: "تواصل", en: "Communication" },
  device_action: { ar: "إجراء على الجهاز", en: "Device action" },
  memory: { ar: "ذاكرة", en: "Memory" },
  schedule: { ar: "جدولة", en: "Scheduling" },
  general: { ar: "مهمة عامة", en: "General task" },
  clarification_needed: { ar: "يحتاج توضيح", en: "Needs clarification" },
  blocked: { ar: "محظور", en: "Blocked" },
  "soc.preserve_evidence": { ar: "حفظ الأدلة", en: "Preserve evidence" },
  "soc.revoke_sessions": { ar: "إنهاء الجلسات", en: "Revoke sessions" },
  "soc.disable_account": { ar: "تعطيل الحساب", en: "Disable account" },
  "soc.isolate_device": { ar: "عزل الجهاز", en: "Isolate device" },
  "soc.rotate_secret": { ar: "تدوير السر", en: "Rotate secret" },
};

export const ACTION_TYPE_LABELS = LABELS;

export function actionTypeLabel(raw: unknown, lang: Lang): string {
  const v = String(raw ?? "");
  const row = LABELS[v];
  return row ? row[lang] : v;
}

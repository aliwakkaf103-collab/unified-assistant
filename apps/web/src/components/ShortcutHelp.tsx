import React, { useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nContext";
import { useFocusTrap } from "./focus";
import { Button } from "./ui";

export type ShortcutLang = "ar" | "en";

// Only shortcuts that really exist in the app. Labels live here (AR + EN) so
// the shared translation tables stay untouched.
export const SHORTCUTS: { keys: string[]; label: Record<ShortcutLang, string> }[] = [
  { keys: ["?"], label: { en: "Show this help", ar: "إظهار هذه المساعدة" } },
  { keys: ["Ctrl", "K"], label: { en: "Open the command palette", ar: "فتح قائمة الأوامر" } },
  { keys: ["Esc"], label: { en: "Close a dialog or menu", ar: "إغلاق النافذة أو القائمة" } },
  { keys: ["Enter"], label: { en: "Send the message", ar: "إرسال الرسالة" } },
  { keys: ["Shift", "Enter"], label: { en: "New line in the message", ar: "سطر جديد في الرسالة" } },
  { keys: ["Tab"], label: { en: "Move to the next control", ar: "الانتقال إلى العنصر التالي" } },
];

export const SHORTCUT_TEXT: Record<ShortcutLang, { title: string; close: string; open: string }> = {
  en: { title: "Keyboard shortcuts", close: "Close", open: "Keyboard shortcuts (?)" },
  ar: { title: "اختصارات لوحة المفاتيح", close: "إغلاق", open: "اختصارات لوحة المفاتيح (?)" },
};

// "?" opens the help, but never while the user is typing or holding a modifier.
export function isHelpKey(e: { key: string; ctrlKey?: boolean; metaKey?: boolean; altKey?: boolean; isComposing?: boolean; target?: unknown }): boolean {
  if (e.key !== "?" || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return false;
  const el = e.target as { tagName?: string; isContentEditable?: boolean } | null | undefined;
  const tag = (el?.tagName ?? "").toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el?.isContentEditable) return false;
  return true;
}

export function ShortcutHelp() {
  const { lang } = useI18n();
  const [open, setOpen] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const txt = SHORTCUT_TEXT[lang];

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isHelpKey(event)) {
        event.preventDefault();
        setOpen(true);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  useFocusTrap(open, () => cardRef.current, () => setOpen(false));

  return (
    <>
      <button type="button" className="icon-btn" aria-label={txt.open} title={txt.open} aria-haspopup="dialog" onClick={() => setOpen(true)}>
        <span aria-hidden="true" style={{ fontWeight: 700 }}>?</span>
      </button>
      {open && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="shortcut-title" onClick={() => setOpen(false)}>
          <div className="modal-card" ref={cardRef} onClick={(e) => e.stopPropagation()}>
            <h2 id="shortcut-title" style={{ marginTop: 0 }}>{txt.title}</h2>
            <ul style={{ listStyle: "none", padding: 0, margin: "0 0 16px" }}>
              {SHORTCUTS.map((s) => (
                <li key={s.keys.join("+")} style={{ display: "flex", justifyContent: "space-between", gap: 12, padding: "6px 0" }}>
                  <span>{s.label[lang]}</span>
                  <span dir="ltr">{s.keys.map((k, i) => <React.Fragment key={k}>{i > 0 && " + "}<kbd>{k}</kbd></React.Fragment>)}</span>
                </li>
              ))}
            </ul>
            <Button type="button" onClick={() => setOpen(false)}>{txt.close}</Button>
          </div>
        </div>
      )}
    </>
  );
}

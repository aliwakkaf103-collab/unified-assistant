import React from "react";
import { useI18n } from "../i18n/I18nContext";
import { Button } from "./ui";

export const BOOT_RETRY_COPY = {
  ar: { title: "تعذّر الوصول للخادم", body: "يمكن الخادم عم يصحى. جلستك لسا محفوظة، جرّب مرة تانية بعد شوي.", retry: "إعادة المحاولة" },
  en: { title: "Can't reach the server", body: "It may be waking up. Your session is still saved. Try again in a moment.", retry: "Try again" },
} as const;

// Shown at boot when the session check failed on the network (offline, or a
// free-tier cold start). Without it a signed-in user lands on the login form.
export function BootRetry({ onRetry }: { onRetry: () => void }) {
  const { lang } = useI18n();
  const c = BOOT_RETRY_COPY[lang === "en" ? "en" : "ar"];
  return (
    <main id="main-content" role="alert" style={{ minHeight: "calc(var(--vh, 1vh) * 100)", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 12, padding: 24, textAlign: "center" }}>
      <h1 style={{ fontSize: 20 }}>{c.title}</h1>
      <p style={{ color: "var(--text-secondary)", maxWidth: 360 }}>{c.body}</p>
      <Button onClick={onRetry}>{c.retry}</Button>
    </main>
  );
}

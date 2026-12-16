import React, { useCallback, useEffect, useState } from "react";
import { Button } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const DISMISS_KEY = "a30_pwa_install_dismissed";

/**
 * PWA install prompt banner. Captures the browser's beforeinstallprompt
 * event and offers a one-tap install. Hidden when the app is already
 * installed (standalone), when the browser never fires the event (iOS
 * Safari), or after the user dismisses it.
 */
export function PwaInstallPrompt() {
  const { t } = useI18n();
  const [deferred, setDeferred] = useState<BeforeInstallPromptEvent | null>(null);
  const [hidden, setHidden] = useState(false);
  // Only offer install once signed in: on the login/register screen the fixed banner covers the form buttons.
  const [authed, setAuthed] = useState(false);
  useEffect(() => {
    const onAuth = (e: Event) => setAuthed(Boolean((e as CustomEvent<boolean>).detail));
    window.addEventListener("a30:auth", onAuth);
    return () => window.removeEventListener("a30:auth", onAuth);
  }, []);

  useEffect(() => {
    if (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) return;
    try {
      if (localStorage.getItem(DISMISS_KEY) === "1") return;
    } catch {
      // Storage unavailable; still allow prompting.
    }
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferred(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => {
      setDeferred(null);
      setHidden(true);
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  const install = useCallback(async () => {
    if (!deferred) return;
    try {
      await deferred.prompt();
      await deferred.userChoice;
    } finally {
      setDeferred(null);
    }
  }, [deferred]);

  const dismiss = useCallback(() => {
    setHidden(true);
    try {
      localStorage.setItem(DISMISS_KEY, "1");
    } catch {
      // Ignore.
    }
  }, []);

  if (!deferred || hidden || !authed) return null;

  return (
    <div
      className="pwa-install-banner"
      role="region"
      aria-label={t("pwaInstallTitle")}
      style={{
        position: "fixed",
        bottom: 16,
        insetInlineStart: 16,
        insetInlineEnd: 16,
        maxWidth: 420,
        marginInlineStart: "auto",
        padding: "12px 14px",
        borderRadius: 12,
        background: "var(--surface)",
        border: "1px solid var(--border)",
        boxShadow: "var(--shadow-card)",
        zIndex: 60,
        display: "flex",
        alignItems: "center",
        gap: 10,
      }}
    >
      <img src="/icons/icon-192.png" alt="" decoding="async" width={36} height={36} style={{ borderRadius: 8 }} />
      <div style={{ flex: 1, fontSize: 14 }}>{t("pwaInstallTitle")}</div>
      <Button variant="primary" onClick={() => void install()}>
        {t("pwaInstallButton")}
      </Button>
      <Button variant="secondary" onClick={dismiss} aria-label={t("pwaInstallDismiss")}>
        {t("pwaInstallDismiss")}
      </Button>
    </div>
  );
}

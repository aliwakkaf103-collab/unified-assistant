import React from "react";
import { Button } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

/** Inline Retry / Dismiss under a failed message bubble (W19). Retry is disabled while a send is in flight. */
export function FailedSendActions({ onRetry, onDismiss, busy }: { onRetry: () => void | Promise<void>; onDismiss: () => void; busy: boolean }) {
  const { t } = useI18n();
  return (
    <div className="msg-failed-actions">
      <Button variant="primary" disabled={busy} onClick={onRetry}>{t("retry")}</Button>
      <Button variant="secondary" disabled={busy} onClick={onDismiss}>{t("dismissFailed")}</Button>
    </div>
  );
}

import React from "react";
import { useI18n } from "../i18n/I18nContext";
import type { TranslationKey } from "../i18n/translations";

/** Which message the composer-side queue indicator shows. waiting = messages that failed to send and are waiting for Retry. */
export function queueIndicatorKey(online: boolean, waiting: number): TranslationKey | null {
  if (!online) return waiting > 0 ? "queueOfflineWaiting" : "queueOffline";
  return waiting > 0 ? "queueBackOnline" : null;
}

/** W17: tells the user why sending does not work offline and how many messages are waiting. Nothing is auto-sent. */
export function OfflineQueue({ online, waiting }: { online: boolean; waiting: number }) {
  const { t } = useI18n();
  const key = queueIndicatorKey(online, waiting);
  if (!key) return null;
  return (
    <p className={`queue-indicator ${online ? "queue-online" : "queue-offline"}`} role="status" aria-live="polite">
      {t(key).replace("{n}", String(waiting))}
    </p>
  );
}

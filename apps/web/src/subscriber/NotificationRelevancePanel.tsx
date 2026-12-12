import React, { useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { useI18n } from "../i18n/I18nContext";

/** M8: read-only relevance measurement (GET /notifications/relevance). Advice only; never mutes anything. */
export type RelevanceItem = {
  type: string; sent: number; read: number; ignored: number; pending: number;
  read_rate: number | null; median_minutes_to_read: number | null; suggest_mute: boolean;
};

export function NotificationRelevancePanel({ initial }: { initial?: RelevanceItem[] } = {}) {
  const { t } = useI18n();
  const [items, setItems] = useState<RelevanceItem[] | null>(initial ?? null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initial) return;
    let alive = true;
    apiFetch<{ items: RelevanceItem[] }>("/notifications/relevance")
      .then((r) => alive && setItems(r.items || []))
      .catch((err) => alive && setError(friendlyError(err)));
    return () => {
      alive = false;
    };
  }, [initial]);

  return (
    <section aria-label={t("relevanceTitle")} data-testid="notification-relevance" style={{ marginBottom: 12 }}>
      <strong role="heading" aria-level={3}>{t("relevanceTitle")}</strong>
      <p className="muted-text" style={{ margin: "4px 0 8px" }}>{t("relevanceHint")}</p>
      {error && <p className="text-danger" role="alert">{error}</p>}
      {items && items.length === 0 && <p className="muted-text">{t("relevanceEmpty")}</p>}
      {items && items.length > 0 && (
        <ul>
          {items.map((i) => (
            <li key={i.type}>
              <span dir="ltr">{i.type}</span>
              {" · "}
              <span>{i.read_rate === null ? "-" : `${Math.round(i.read_rate * 100)}%`}</span>
              {" · "}
              <span>{i.read} {t("relevanceRead")} / {i.ignored} {t("relevanceIgnored")}</span>
              {i.suggest_mute && <em> · {t("relevanceMuteHint")}</em>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

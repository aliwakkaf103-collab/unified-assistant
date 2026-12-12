import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Badge, Button, Card, EmptyState } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { TranslationKey } from "../i18n/translations";
import { QuietHoursPanel } from "./QuietHoursPanel";
import { NotificationRelevancePanel } from "./NotificationRelevancePanel";

export type NotifPref = { type: string; enabled: boolean };

export const NOTIF_TYPE_LABEL_KEYS: Record<string, TranslationKey> = {
  task: "notifPrefsTypeTask",
  gmail_token_maintenance: "notifPrefsTypeGmail",
  monitor_stuck_tasks: "notifPrefsTypeStuck",
  monitor_site_down: "notifPrefsTypeSiteDown",
  monitor_backup: "notifPrefsTypeBackup",
};

/** P04: on/off toggle per notification type (GET/PUT /notifications/preferences). */
export function NotificationPrefsPanel({ initial }: { initial?: NotifPref[] } = {}) {
  const { t } = useI18n();
  const [prefs, setPrefs] = useState<NotifPref[] | null>(initial ?? null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    if (initial) return;
    let alive = true;
    apiFetch<{ items: NotifPref[] }>("/notifications/preferences")
      .then((r) => alive && setPrefs(r.items || []))
      .catch((err) => alive && setError(friendlyError(err)));
    return () => {
      alive = false;
    };
  }, [initial]);

  const toggle = async (type: string, enabled: boolean) => {
    setBusy(type);
    setError(null);
    setSaved(false);
    const before = prefs;
    setPrefs((cur) => (cur || []).map((p) => (p.type === type ? { ...p, enabled } : p)));
    try {
      const r = await apiFetch<{ items: NotifPref[] }>("/notifications/preferences", { method: "PUT", body: JSON.stringify({ preferences: { [type]: enabled } }) });
      setPrefs(r.items || []);
      setSaved(true);
    } catch (err) {
      setPrefs(before);
      setError(friendlyError(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <section aria-label={t("notifPrefsTitle")} data-testid="notif-prefs" style={{ marginBottom: 12 }}>
      <strong role="heading" aria-level={3}>{t("notifPrefsTitle")}</strong>
      <p className="muted-text" style={{ margin: "4px 0 8px" }}>{t("notifPrefsHint")}</p>
      {error && <p className="text-danger" role="alert">{error}</p>}
      {prefs === null && !error && <span>{t("notifPrefsLoading")}</span>}
      {(prefs || []).map((p) => {
        const key = NOTIF_TYPE_LABEL_KEYS[p.type];
        const label = key ? t(key) : p.type;
        return (
          <label key={p.type} style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 44 }}>
            <input type="checkbox" checked={p.enabled} disabled={busy === p.type} onChange={(e) => void toggle(p.type, e.target.checked)} />
            <span dir="auto">{label}</span>
          </label>
        );
      })}
      <span role="status" className="sr-only">{saved ? t("notifPrefsSaved") : ""}</span>
      {saved && <p className="muted-text" aria-hidden="true">{t("notifPrefsSaved")}</p>}
    </section>
  );
}

/**
 * C06: subscriber's own notifications center. Lists user-scoped notifications
 * and marks individual ones read via POST /notifications/{id}/read.
 */
export function SubscriberNotificationsCenter() {
  const { t, lang } = useI18n();
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(false);
  const [markingId, setMarkingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ApiList>("/notifications");
      setItems(res.items || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const markRead = useCallback(async (id: string) => {
    setMarkingId(id);
    setError(null);
    try {
      await apiFetch(`/notifications/${encodeURIComponent(id)}/read`, { method: "POST" });
      setItems((prev) => prev.map((n) => (String(n.id) === id ? { ...n, read_at: new Date().toISOString() } : n)));
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setMarkingId(null);
    }
  }, []);

  const unread = items.filter((n) => !n.read_at).length;

  return (
    <Card
      actions={
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {unread > 0 && <Badge tone="warning">{t("subNotificationsUnread")}: {unread}</Badge>}
          <Button variant="secondary" onClick={() => void load()} disabled={loading}>
            {t("subRefresh")}
          </Button>
        </div>
      }
    >
      <NotificationPrefsPanel />
      <QuietHoursPanel />
        <NotificationRelevancePanel />
      {error && <p className="text-danger" role="alert">{error}</p>}
      {items.length === 0 && !loading && <EmptyState message={t("subNotificationsEmpty")} />}
      {items.length > 0 && (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {items.map((n) => {
            const id = String(n.id);
            const isRead = Boolean(n.read_at);
            return (
              <li
                key={id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                  padding: "8px 10px",
                  borderRadius: 8,
                  background: isRead ? "transparent" : "var(--bg-elevated)",
                }}
              >
                <div style={{ opacity: isRead ? 0.65 : 1 }}>
                  <div style={{ fontWeight: isRead ? 400 : 600 }} dir="auto">{String(n.title || "")}</div>
                  {Boolean(n.body) && <div style={{ fontSize: 13 }} dir="auto">{String(n.body)}</div>}
                  <div style={{ fontSize: 12 }} className="text-muted">
                    <bdi dir="ltr">{String(n.notification_type || "")}</bdi> · {formatDateTime(n.created_at, lang)}
                  </div>
                </div>
                {!isRead && (
                  <Button variant="secondary" onClick={() => void markRead(id)} disabled={markingId === id}>
                    {t("subNotificationsMarkRead")}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

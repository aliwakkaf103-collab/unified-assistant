import React, { useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { QUIET_DEFAULT, QuietHours, browserZone, quietWindowValid } from "./quietHours";

/** M8: quiet hours (GET/PUT /notifications/quiet-hours). The zone defaults to this browser's zone until saved. */
export function QuietHoursPanel({ initial }: { initial?: QuietHours } = {}) {
  const { t } = useI18n();
  const [q, setQ] = useState<QuietHours | null>(initial ?? null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (initial) return;
    let alive = true;
    apiFetch<QuietHours>("/notifications/quiet-hours")
      .then((r) => alive && setQ(r.tz === QUIET_DEFAULT.tz && !r.enabled ? { ...r, tz: browserZone() } : r))
      .catch((err) => alive && setError(friendlyError(err)));
    return () => {
      alive = false;
    };
  }, [initial]);

  const save = async (next: QuietHours) => {
    setQ(next);
    setSaved(false);
    setError(null);
    if (!quietWindowValid(next.start, next.end)) return;
    setBusy(true);
    try {
      const r = await apiFetch<QuietHours>("/notifications/quiet-hours", {
        method: "PUT",
        body: JSON.stringify({ enabled: next.enabled, start: next.start, end: next.end, tz: next.tz }),
      });
      setQ(r);
      setSaved(true);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label={t("quietHoursTitle")} data-testid="quiet-hours" style={{ marginBottom: 12 }}>
      <strong role="heading" aria-level={3}>{t("quietHoursTitle")}</strong>
      <p className="muted-text" style={{ margin: "4px 0 8px" }}>{t("quietHoursHint")}</p>
      {error && <p className="text-danger" role="alert">{error}</p>}
      {q && (
        <>
          <label style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 44 }}>
            <input type="checkbox" checked={q.enabled} disabled={busy} onChange={(e) => void save({ ...q, enabled: e.target.checked })} />
            <span>{t("quietHoursEnable")}</span>
          </label>
          <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
            <label>
              {t("quietHoursFrom")}{" "}
              <input type="time" dir="ltr" value={q.start} disabled={busy} onChange={(e) => void save({ ...q, start: e.target.value })} />
            </label>
            <label>
              {t("quietHoursTo")}{" "}
              <input type="time" dir="ltr" value={q.end} disabled={busy} onChange={(e) => void save({ ...q, end: e.target.value })} />
            </label>
            <bdi dir="ltr" className="muted-text">{q.tz}</bdi>
          </div>
        </>
      )}
      <span role="status" className="sr-only">{saved ? t("quietHoursSaved") : ""}</span>
      {saved && <p className="muted-text" aria-hidden="true">{t("quietHoursSaved")}</p>}
    </section>
  );
}

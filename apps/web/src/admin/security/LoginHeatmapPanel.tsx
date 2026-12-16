import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Button } from "../../components/ui";
import { useI18n } from "../../i18n/I18nContext";

interface AuditEvent {
  id: string;
  outcome: string;
  occurred_at: string;
}

const DAYS = 7;
const HOURS = 24;

/** B03: login-attempt heatmap - weekday x hour grid over auth.session.created
 * audit events, split success/failure. Client-side bucketing over the last
 * 100 events (the audit endpoint's page cap). */
export function LoginHeatmapPanel() {
  const { t, lang } = useI18n();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ items: AuditEvent[] }>("/audit/events?action=auth.session.created&limit=100");
      setEvents(res.items || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const grid = useMemo(() => {
    // grid[weekday(0=Mon)][hour] = { success, failed }
    const cells: { success: number; failed: number }[][] = Array.from({ length: DAYS }, () =>
      Array.from({ length: HOURS }, () => ({ success: 0, failed: 0 }))
    );
    for (const e of events) {
      const d = new Date(e.occurred_at);
      if (Number.isNaN(d.getTime())) continue;
      const weekday = (d.getDay() + 6) % 7; // JS Sunday=0 -> Monday=0
      const cell = cells[weekday][d.getHours()];
      if (e.outcome === "success") cell.success += 1;
      else cell.failed += 1;
    }
    return cells;
  }, [events]);

  const maxCount = useMemo(
    () => Math.max(1, ...grid.flat().map((c) => c.success + c.failed)),
    [grid]
  );

  const dayNames = useMemo(() => {
    const fmt = new Intl.DateTimeFormat(lang === "ar" ? "ar-u-nu-latn" : "en", { weekday: "short" });
    // 2024-01-01 was a Monday
    return Array.from({ length: 7 }, (_, i) => fmt.format(new Date(2024, 0, 1 + i)));
  }, [lang]);

  return (
    <section aria-label={t("loginHeatmap")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>
          {t("loginHeatmap")} ({events.length})
        </h3>
        <Button variant="secondary" disabled={loading} onClick={() => void load()}>
          {t("refresh")}
        </Button>
      </header>
      {error ? <p role="alert">{error}</p> : null}
      <table aria-label={t("loginHeatmapGrid")}>
        <thead>
          <tr>
            <th scope="col" />
            {Array.from({ length: HOURS }, (_, h) => (
              <th scope="col" key={h} style={{ fontSize: 9 }}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {grid.map((row, weekday) => (
            <tr key={weekday}>
              <th scope="col">{dayNames[weekday]}</th>
              {row.map((cell, hour) => {
                const total = cell.success + cell.failed;
                const intensity = total / maxCount;
                const color = cell.failed > 0 ? `rgba(220, 38, 38, ${0.15 + 0.7 * intensity})` : `rgba(22, 163, 74, ${0.1 + 0.6 * intensity})`;
                return (
                  <td
                    key={hour}
                    title={`${dayNames[weekday]} ${hour}:00 - ${cell.success} ${t("taskStepOk")} / ${cell.failed} ${t("taskStepFailed")}`}
                    style={{ width: 18, height: 18, background: total ? color : "transparent", border: "1px solid var(--border, #333)" }}
                  />
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        <small>{t("loginHeatmapHint")}</small>
      </p>
    </section>
  );
}

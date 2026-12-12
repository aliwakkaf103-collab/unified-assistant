import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import { useI18n } from "../../i18n/I18nContext";
import { SOC_LABEL_KEYS } from "../../screens/SocSecurityScreen";

const INCIDENT_STATUSES = ["detected", "triaged", "investigating", "contained", "resolved", "closed"] as const;

/** B01: incidents board polish - status filter, severity/status badges,
 * executive brief, and lifecycle transitions via the status endpoint. */
export function IncidentsBoard() {
  const { t } = useI18n();
  const socLabel = (v: string) => (SOC_LABEL_KEYS[v] ? t(SOC_LABEL_KEYS[v]) : v);
  const [incidents, setIncidents] = useState<Record<string, unknown>[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const onReload = useCallback(async () => {
    const res = await apiFetch<{ items: Record<string, unknown>[] }>("/soc/incidents");
    setIncidents(res.items || []);
  }, []);

  useEffect(() => {
    onReload().catch(() => setError(t("errINTERNAL_ERROR")));
  }, [onReload, t]);

  const filtered = useMemo(
    () => (statusFilter === "all" ? incidents : incidents.filter((i) => String(i.status) === statusFilter)),
    [incidents, statusFilter]
  );

  const setStatus = async (incidentId: string, status: string) => {
    setBusyId(incidentId);
    setError(null);
    try {
      await apiFetch(`/soc/incidents/${incidentId}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
      await onReload();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusyId("");
    }
  };

  return (
    <section aria-label={t("incidentsBoard")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>
          {t("incidentsBoard")} ({filtered.length})
        </h3>
        <select aria-label={t("incidentFilterStatus")} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">{t("incidentFilterAll")}</option>
          {INCIDENT_STATUSES.map((s) => (
            <option key={s} value={s}>
              {socLabel(s)}
            </option>
          ))}
        </select>
      </header>
      {error ? <p role="alert">{error}</p> : null}
      {!filtered.length ? <p>{t("incidentNone")}</p> : null}
      {filtered.map((i) => {
        const id = String(i.id);
        return (
          <article key={id} style={{ border: "1px solid var(--border, #333)", borderRadius: 8, padding: 12, marginBottom: 8 }}>
            <header style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <strong>{String(i.title)}</strong>
              <Badge>{socLabel(String(i.severity))}</Badge>
              <Badge>{socLabel(String(i.status))}</Badge>
            </header>
            {i.executive_brief ? <p>{String(i.executive_brief)}</p> : <p>{String(i.summary || "")}</p>}
            <footer style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {INCIDENT_STATUSES.filter((s) => s !== String(i.status)).map((s) => (
                <Button key={s} variant="secondary" disabled={busyId === id} onClick={() => void setStatus(id, s)}>
                  {t("incidentMarkAs").replace("{status}", socLabel(s))}
                </Button>
              ))}
            </footer>
          </article>
        );
      })}
    </section>
  );
}

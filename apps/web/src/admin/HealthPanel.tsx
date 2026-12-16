import React, { useCallback, useEffect, useState } from "react";
import { ApiClientError, apiFetch, friendlyError } from "../api/client";
import { Badge, Button, Card, StateBanner } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { statusLabel } from "../i18n/statusLabel";

export type Health = {
  git_commit?: string | null;
  accounts?: number;
  tenants_active?: number;
  tasks?: { by_status?: Record<string, number>; completed_24h?: number; failed_24h?: number; last_completed_at?: string | null };
  messages_24h?: number;
  outbox_pending?: number;
  audit_events_24h?: number;
  worker_heartbeat_age_seconds?: number | null;
  llm_key_present?: boolean;
  generated_at?: string;
};

// The worker writes its heartbeat every few seconds; two minutes without one means it is down.
export const HEARTBEAT_STALE_SECONDS = 120;

export function workerState(age: number | null | undefined): "ok" | "stale" | "unknown" {
  if (age === null || age === undefined) return "unknown";
  return age > HEARTBEAT_STALE_SECONDS ? "stale" : "ok";
}

/** S30: prominent alarm when the worker heartbeat is stale. Renders nothing otherwise. */
export function WorkerAlarm({ ageSeconds }: { ageSeconds: number | null | undefined }) {
  const { t } = useI18n();
  if (workerState(ageSeconds) !== "stale") return null;
  return <StateBanner tone="error" message={t("healthWorkerAlarm")} />;
}

/** P27: owner-only platform health page. The API enforces the owner gate; a 403 hides the panel. */
export function HealthPanel() {
  const { t, lang } = useI18n();
  const [health, setHealth] = useState<Health | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "forbidden" | "error">("loading");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState((s) => (s === "ready" ? s : "loading"));
    setError(null);
    try {
      setHealth(await apiFetch<Health>("/admin/health"));
      setState("ready");
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 403) {
        setState("forbidden");
        return;
      }
      setError(friendlyError(err));
      setState("error");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (state === "forbidden") return null;
  if (state === "error") return <StateBanner tone="error" message={error || t("healthLoadFailed")} onRetry={() => void load()} retryLabel={t("retry")} />;
  if (state === "loading" || !health) return <Card title={t("healthTitle")}><p className="muted-text" role="status">{t("loadingData")}</p></Card>;

  const tasks = health.tasks || {};
  const ws = workerState(health.worker_heartbeat_age_seconds);
  const wsKey = ws === "ok" ? "healthWorkerOk" : ws === "stale" ? "healthWorkerStale" : "healthWorkerUnknown";
  return (
    <Card title={t("healthTitle")}>
      <WorkerAlarm ageSeconds={health.worker_heartbeat_age_seconds} />
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 8 }}>
        <Badge>{t("healthWorker")}: {t(wsKey)}{ws !== "unknown" ? ` (${health.worker_heartbeat_age_seconds}s)` : ""}</Badge>
        <Badge>{t("healthLlmKey")}: {health.llm_key_present ? t("healthYes") : t("healthNo")}</Badge>
        <Button variant="secondary" onClick={() => void load()}>{t("healthRefresh")}</Button>
      </div>
      <p>{t("healthCommit")}: <strong dir="ltr">{String(health.git_commit || "-")}</strong></p>
      <p>{t("healthCompleted24")}: <strong dir="auto">{String(tasks.completed_24h ?? 0)}</strong> · {t("healthFailed24")}: <strong dir="auto">{String(tasks.failed_24h ?? 0)}</strong></p>
      {tasks.last_completed_at ? <p>{t("healthLastCompleted")}: <span dir="auto">{formatDateTime(tasks.last_completed_at, lang)}</span></p> : null}
      <p>{t("healthMessages24")}: <strong dir="auto">{String(health.messages_24h ?? 0)}</strong> · {t("healthOutbox")}: <strong dir="auto">{String(health.outbox_pending ?? 0)}</strong></p>
      <p>{t("healthAccounts")}: <strong dir="auto">{String(health.accounts ?? 0)}</strong></p>
      {Object.keys(tasks.by_status || {}).length > 0 && (
        <p>{t("healthByStatus")}: {Object.entries(tasks.by_status || {}).map(([k, v]) => <Badge key={k}>{statusLabel(t, k)} {v}</Badge>)}</p>
      )}
      {health.generated_at ? <p className="muted-text">{t("healthUpdatedAt")}: <span dir="auto">{formatDateTime(health.generated_at, lang)}</span></p> : null}
    </Card>
  );
}

import React, { useCallback, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Button, Card } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

/**
 * C10: subscriber data export. Honest scope: there is no backend export
 * pipeline, so this panel assembles the export client-side from the same
 * tenant/user-scoped endpoints the subscriber can already read, and
 * downloads it as one JSON file. Nothing leaves the account that the
 * subscriber could not already see in the app.
 */
const EXPORT_ENDPOINTS: { key: string; path: string }[] = [
  { key: "profile", path: "/me" },
  { key: "tasks", path: "/tasks?limit=100" },
  { key: "memory", path: "/memory/search?limit=100" },
  { key: "documents", path: "/documents?limit=100" },
  { key: "integrations", path: "/integrations" },
  { key: "notifications", path: "/notifications" },
  { key: "usage", path: "/usage?limit=100" },
  { key: "budget", path: "/budgets" },
];

export function SubscriberDataExport() {
  const { t } = useI18n();
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const runExport = useCallback(async () => {
    setRunning(true);
    setError(null);
    setDone(null);
    try {
      const bundle: Record<string, unknown> = {
        exported_at: new Date().toISOString(),
        source: "a30-subscriber-self-service-export",
      };
      for (const { key, path } of EXPORT_ENDPOINTS) {
        bundle[key] = await apiFetch(path);
      }
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `a30-export-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      setDone(t("subExportDone"));
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setRunning(false);
    }
  }, [t]);

  return (
    <Card>
      <p style={{ marginTop: 0 }}>{t("subExportExplainer")}</p>
      <ul style={{ marginTop: 0 }}>
        {EXPORT_ENDPOINTS.map(({ key }) => (
          <li key={key}>{t(`subExportSection_${key}` as Parameters<typeof t>[0])}</li>
        ))}
      </ul>
      {error && <p className="text-danger" role="alert">{error}</p>}
      {done && <p className="text-success" role="status">{done}</p>}
      <Button variant="primary" onClick={() => void runExport()} disabled={running}>
        {running ? t("subExportRunning") : t("subExportButton")}
      </Button>
      <p className="text-muted" style={{ marginBottom: 0, marginTop: 8 }}>
        {t("subExportHonestScope")}
      </p>
    </Card>
  );
}

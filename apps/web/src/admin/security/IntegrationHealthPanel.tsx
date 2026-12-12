import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import { statusLabel } from "../../i18n/statusLabel";
import { formatDate, formatDateTime } from "../../i18n/formatTime";
import { useI18n } from "../../i18n/I18nContext";

interface Integration {
  id: string;
  provider: string;
  name: string;
  scopes: string;
  status: string;
  updated_at: string;
}

interface AppNotification {
  id: string;
  notification_type: string;
  title: string;
  body: string;
  created_at: string;
}

/** B06: integration health panel - connection status plus the Gmail token
 * expiry/failure alerts raised by the G01 maintenance job. */
export function IntegrationHealthPanel() {
  const { t, lang } = useI18n();
  const [integrations, setIntegrations] = useState<Integration[]>([]);
  const [alerts, setAlerts] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [intg, notes] = await Promise.all([
        apiFetch<{ items: Integration[] }>("/integrations"),
        apiFetch<{ items: AppNotification[] }>("/notifications"),
      ]);
      setIntegrations(intg.items || []);
      setAlerts((notes.items || []).filter((n) => n.notification_type === "gmail_token_maintenance"));
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const gmail = useMemo(() => integrations.find((i) => i.provider === "google" && i.scopes.includes("gmail")), [integrations]);

  return (
    <section aria-label={t("integrationHealth")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>{t("integrationHealth")}</h3>
        <Button variant="secondary" disabled={loading} onClick={() => void load()}>
          {t("refresh")}
        </Button>
      </header>
      {error ? <p role="alert">{error}</p> : null}
      {!error && !loading && integrations.length === 0 ? <p>{t("integrationsEmpty")}</p> : null}
      <p>
        {t("integrationGmail")}:{" "}
        {gmail ? <Badge>{statusLabel(t, gmail.status)}</Badge> : <Badge>{t("integrationNotConnected")}</Badge>}
      </p>
      {alerts.length ? (
        <div role="alert">
          <strong>{t("integrationAlertTitle")}</strong>
          <ul>
            {alerts.slice(0, 3).map((a) => (
              <li key={a.id}>
                {formatDate(a.created_at, lang)} - {a.title}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p>
          <small>{t("integrationNoAlerts")}</small>
        </p>
      )}
      <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t("emailLogKind")}</th>
            <th scope="col">{t("integrationName")}</th>
            <th scope="col">{t("emailLogStatus")}</th>
            <th scope="col">{t("integrationUpdated")}</th>
          </tr>
        </thead>
        <tbody>
          {integrations.map((i) => (
            <tr key={i.id}>
              <td data-label={t("emailLogKind")}>
                <Badge>{i.provider}</Badge>
              </td>
              <td data-label={t("integrationName")} dir="auto">{i.name}</td>
              <td data-label={t("emailLogStatus")}>{i.status}</td>
              <td data-label={t("integrationUpdated")}>{formatDateTime(i.updated_at, lang)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </section>
  );
}

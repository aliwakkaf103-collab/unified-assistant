import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import { statusLabel } from "../../i18n/statusLabel";
import { formatDateTime } from "../../i18n/formatTime";
import { useI18n } from "../../i18n/I18nContext";

interface MailDelivery {
  id: string;
  recipient: string;
  kind: string;
  channel: string;
  status: string;
  error: string | null;
  created_at: string;
}

/** B05: transactional email delivery log (mail_deliveries) for the owner. */
export function EmailLogPanel() {
  const { t, lang } = useI18n();
  const [items, setItems] = useState<MailDelivery[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // P25: filters and retry-failed.
  const [status, setStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [retryMsg, setRetryMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (status) qs.set("status", status);
      if (dateFrom) qs.set("date_from", dateFrom);
      if (dateTo) qs.set("date_to", dateTo);
      const q = qs.toString();
      const path = q ? "/admin/email-log?" + q : "/admin/email-log";
      const res = await apiFetch<{ deliveries: MailDelivery[] }>(path);
      setItems(res.deliveries || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [t, status, dateFrom, dateTo]);

  async function retryFailed() {
    setRetryMsg(null);
    try {
      const res = await apiFetch<{ queued: number; skipped_not_retryable: number }>("/admin/email-log/retry-failed", { method: "POST" });
      setRetryMsg(`${t("emailLogRetryQueued")} ${res.queued} / ${t("emailLogRetrySkipped")} ${res.skipped_not_retryable}`);
      await load();
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <section aria-label={t("emailLogPanel")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>{t("emailLogPanel")}</h3>
        <Button variant="secondary" disabled={loading} onClick={() => void load()}>
          {t("refresh")}
        </Button>
      </header>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end", marginBottom: 8 }}>
        <label>
          <span>{t("emailLogStatus")}</span>
          <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">{t("emailLogFilterAll")}</option>
            <option value="sent">{statusLabel(t, "sent")}</option>
            <option value="failed">{statusLabel(t, "failed")}</option>
            <option value="retried">{t("emailLogStatusRetried")}</option>
          </select>
        </label>
        <label>
          <span>{t("emailLogDateFrom")}</span>
          <input className="input" dir="ltr" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </label>
        <label>
          <span>{t("emailLogDateTo")}</span>
          <input className="input" dir="ltr" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </label>
        <Button variant="secondary" disabled={loading} onClick={() => void retryFailed()}>{t("emailLogRetryFailed")}</Button>
      </div>
      {retryMsg ? <p role="status">{retryMsg}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {!error && !items.length && !loading ? <p>{t("emailLogEmpty")}</p> : null}
      <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t("emailLogWhen")}</th>
            <th scope="col">{t("emailLogRecipient")}</th>
            <th scope="col">{t("emailLogKind")}</th>
            <th scope="col">{t("emailLogChannel")}</th>
            <th scope="col">{t("emailLogStatus")}</th>
            <th scope="col">{t("emailLogError")}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((m) => (
            <tr key={m.id}>
              <td data-label={t("emailLogWhen")}>{formatDateTime(m.created_at, lang)}</td>
              <td data-label={t("emailLogRecipient")}><bdi dir="ltr">{m.recipient}</bdi></td>
              <td data-label={t("emailLogKind")}>
                <Badge>{m.kind}</Badge>
              </td>
              <td data-label={t("emailLogChannel")} dir="ltr">{m.channel}</td>
              <td data-label={t("emailLogStatus")}>
                <Badge>{m.status === "retried" ? t("emailLogStatusRetried") : statusLabel(t, m.status)}</Badge>
              </td>
              <td data-label={t("emailLogError")} dir="auto">{m.error || ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </section>
  );
}

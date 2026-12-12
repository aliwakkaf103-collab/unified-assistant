import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Badge, Button, Card, ConfirmDialog } from "../components/ui";
import { statusLabel } from "../i18n/statusLabel";
import { useI18n } from "../i18n/I18nContext";
import { Pager, SortableTh, useTableControls } from "./tableControls";

/**
 * C05: subscriber's own integrations page. Lists tenant-scoped connections
 * from /integrations with provider, scopes and status, and lets the
 * subscriber disconnect one via POST /integrations/{id}/revoke.
 */
export function SubscriberIntegrationsPage() {
  const { t } = useI18n();
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ApiList>("/integrations");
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

  const revoke = useCallback(
    async (id: string) => {
      setRevokingId(id);
      setError(null);
      setNotice(null);
      try {
        await apiFetch(`/integrations/${encodeURIComponent(id)}/revoke`, { method: "POST" });
        setNotice(t("subIntegrationsRevoked"));
        await load();
      } catch (err) {
        setError(friendlyError(err));
      } finally {
        setRevokingId(null);
      }
    },
    [load, t],
  );

  const statusTone = (status: string): "neutral" | "success" | "warning" | "danger" => {
    if (["active", "connected"].includes(status)) return "success";
    if (["error", "expired"].includes(status)) return "danger";
    return "neutral";
  };

  const tc = useTableControls<Record<string, unknown>>(items, {
    provider: (x) => String(x.provider || ""),
    name: (x) => String(x.name || ""),
    scopes: (x) => String(x.scopes || ""),
    status: (x) => String(x.status || ""),
  });

  return (
    <Card
      actions={
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {t("subRefresh")}
        </Button>
      }
    >
      {error && <p className="text-danger" role="alert">{error}</p>}
      {notice && <p className="text-success" role="status">{notice}</p>}
      {items.length === 0 && !loading && <span>{t("subIntegrationsEmpty")}</span>}
      {items.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <SortableTh label={t("subIntegrationsColProvider")} col="provider" controls={tc} />
              <SortableTh label={t("subIntegrationsColName")} col="name" controls={tc} />
              <SortableTh label={t("subIntegrationsColScopes")} col="scopes" controls={tc} />
              <SortableTh label={t("subIntegrationsColStatus")} col="status" controls={tc} />
              <th scope="col">{t("subIntegrationsColActions")}</th>
            </tr>
          </thead>
          <tbody>
            {tc.pageItems.map((item) => {
              const id = String(item.id);
              return (
                <tr key={id}>
                  <td data-label={t("subIntegrationsColProvider")} dir="ltr">{String(item.provider || "")}</td>
                  <td data-label={t("subIntegrationsColName")} dir="auto">{String(item.name || "")}</td>
                  <td data-label={t("subIntegrationsColScopes")} dir="ltr" style={{ maxWidth: 280, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {String(item.scopes || "")}
                  </td>
                  <td data-label={t("subIntegrationsColStatus")}>
                    <Badge tone={statusTone(String(item.status || ""))}>{statusLabel(t, item.status || "")}</Badge>
                  </td>
                  <td data-label={t("subIntegrationsColActions")}>
                    <Button variant="danger" onClick={() => setConfirmRevokeId(id)} disabled={revokingId === id}>
                      {t("subIntegrationsDisconnect")}
                    </Button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <Pager controls={tc} />
      <ConfirmDialog
        open={confirmRevokeId !== null}
        title={t("confirmSensitiveTitle")}
        message={t("confirmDisconnectIntegrationMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setConfirmRevokeId(null)}
        onConfirm={async () => {
          const id = confirmRevokeId;
          setConfirmRevokeId(null);
          if (id) await revoke(id);
        }}
      />
    </Card>
  );
}

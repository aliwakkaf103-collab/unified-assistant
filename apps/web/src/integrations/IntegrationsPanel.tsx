import React, { useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Badge, Button, ConfirmDialog } from "../components/ui";
import { statusLabel } from "../i18n/statusLabel";
import { useI18n } from "../i18n/I18nContext";

/**
 * G08: integration disconnect / revoke controls.
 *
 * "Revoke" calls POST /integrations/{id}/revoke (server also revokes the OAuth
 * grant at the provider); "Disconnect" calls DELETE /integrations/{id} which
 * removes the local connection. Both confirm first, then trigger a reload.
 */
export function IntegrationsPanel({
  integrations,
  onReload,
}: {
  integrations: Record<string, unknown>[];
  onReload: () => Promise<void>;
}) {
  const { t } = useI18n();
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<{ id: string; action: "revoke" | "disconnect" } | null>(null);

  const act = async (integrationId: string, action: "revoke" | "disconnect") => {
    setBusyId(integrationId);
    setError(null);
    try {
      if (action === "revoke") {
        await apiFetch(`/integrations/${integrationId}/revoke`, { method: "POST" });
      } else {
        await apiFetch(`/integrations/${integrationId}`, { method: "DELETE" });
      }
      await onReload();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusyId("");
    }
  };

  if (!integrations.length) {
    return <p>{t("integrationNone")}</p>;
  }
  return (
    <div>
      {integrations.map((i) => {
        const id = String(i.id);
        return (
          <div key={id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: 8, gap: 8 }}>
            <span>
              <Badge>{String(i.provider)}</Badge> {String(i.name)}
              {i.status ? <Badge>{statusLabel(t, i.status)}</Badge> : null}
            </span>
            <span style={{ display: "flex", gap: 6 }}>
              <Button variant="secondary" disabled={busyId === id} onClick={() => setPending({ id, action: "revoke" })}>
                {t("integrationRevoke")}
              </Button>
              <Button variant="danger" disabled={busyId === id} onClick={() => setPending({ id, action: "disconnect" })}>
                {t("integrationDisconnect")}
              </Button>
            </span>
          </div>
        );
      })}
      {error ? <p role="alert">{error}</p> : null}
      {/* Same in-app confirm as the rest of the app (focus trap, themed, RTL);
          window.confirm blocked the tab and escaped the app's direction/theme. */}
      <ConfirmDialog
        open={pending !== null}
        title={t("confirmSensitiveTitle")}
        message={pending ? t("integrationConfirm").replace("{action}", pending.action === "revoke" ? t("integrationRevoke") : t("integrationDisconnect")) : ""}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setPending(null)}
        onConfirm={() => {
          const p = pending;
          setPending(null);
          if (p) void act(p.id, p.action);
        }}
      />
    </div>
  );
}

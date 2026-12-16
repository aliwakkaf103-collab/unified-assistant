import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Badge, Button, ConfirmDialog, StateBanner } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";

export type PairingState = Record<string, { paired: boolean; active_tokens: number; last_used_at: string | null }>;

/** One fetch of pairing state for the whole device list; refresh() re-reads it after a pair/revoke. */
export function usePairingStatus(deviceCount: number, enabled: boolean): { state: PairingState; refresh: () => Promise<void> } {
  const [state, setState] = useState<PairingState>({});
  const refresh = useCallback(async () => {
    try {
      const r = await apiFetch<{ items: PairingState }>("/devices/pairing-status");
      setState(r.items || {});
    } catch {
      setState({});
    }
  }, []);
  useEffect(() => {
    if (enabled) void refresh();
  }, [enabled, deviceCount, refresh]);
  return { state, refresh };
}

type Fresh = { code: string; tenant_slug: string; expires_at: string };

export function DevicePairingControls({
  device,
  pairing,
  onChanged,
}: {
  device: Record<string, unknown>;
  pairing: PairingState[string] | undefined;
  onChanged: () => Promise<void>;
}) {
  const { t, lang } = useI18n();
  const id = String(device.id);
  const revoked = device.status === "revoked";
  const [fresh, setFresh] = useState<Fresh | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);

  async function makeCode() {
    setError(null);
    try {
      const r = await apiFetch<Fresh>(`/devices/${id}/pairing-code`, { method: "POST" });
      setFresh(r);
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 6 }} data-testid={`device-pairing-${id}`}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        {revoked ? <Badge>{t("deviceRevoked")}</Badge> : <Badge>{pairing?.paired ? t("devicePaired") : t("deviceNotPaired")}</Badge>}
        {!revoked && (
          <Button type="button" variant="secondary" onClick={makeCode}>{t("devicePairCode")}</Button>
        )}
        {!revoked && (
          <Button type="button" variant="danger" onClick={() => setConfirmOpen(true)}>{t("deviceRevoke")}</Button>
        )}
      </div>
      {error && <StateBanner tone="error" message={error} />}
      {fresh && !revoked && (
        <StateBanner
          tone="info"
          message={`${t("devicePairCodeShownOnce")}: ${fresh.code} · ${t("deviceWorkspaceSlug")}: ${fresh.tenant_slug} · ${formatDateTime(fresh.expires_at, lang)}`}
        />
      )}
      <ConfirmDialog
        open={confirmOpen}
        title={t("confirmSensitiveTitle")}
        message={t("confirmRevokeDeviceMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={async () => {
          setConfirmOpen(false);
          setError(null);
          try {
            await apiFetch(`/devices/${id}/revoke`, { method: "POST" });
            setFresh(null);
            await onChanged();
          } catch (err) {
            setError(friendlyError(err));
          }
        }}
      />
    </div>
  );
}

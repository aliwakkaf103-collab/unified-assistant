import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Badge, Button, Card } from "../../components/ui";
import { useI18n } from "../../i18n/I18nContext";

/**
 * B08: emergency-stop (lockdown) status panel. Honest scope: read-only.
 * Lockdown is intentionally env-controlled (A30_LOCKDOWN) - there is no
 * in-app toggle, because a security freeze must not depend on the app or its
 * database being healthy. This panel shows the current state from the
 * unauthenticated /public/status endpoint and operator guidance for changing
 * it at the platform level.
 */
export function LockdownStatusPanel() {
  const { t } = useI18n();
  const [frozen, setFrozen] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ frozen?: boolean }>("/public/status");
      setFrozen(res.frozen === true);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Card
      title={t("lockdownTitle")}
      actions={
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {t("lockdownRefresh")}
        </Button>
      }
    >
      {error && <p className="text-danger" role="alert">{error}</p>}
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
        <span>{t("lockdownStateLabel")}</span>
        {frozen === null ? (
          <Badge tone="neutral">{t("lockdownUnknown")}</Badge>
        ) : frozen ? (
          <Badge tone="danger">{t("lockdownActive")}</Badge>
        ) : (
          <Badge tone="success">{t("lockdownOff")}</Badge>
        )}
      </div>
      <p style={{ marginTop: 0 }}>{t("lockdownExplainer")}</p>
      <ul style={{ marginTop: 0 }}>
        <li>
          <code>A30_LOCKDOWN=1</code> {t("lockdownHowEnable")}
        </li>
        <li>
          <code>A30_LOCKDOWN=0</code> {t("lockdownHowDisable")}
        </li>
        <li>
          <code>A30_LOCKDOWN_ALLOWED_EMAILS</code> {t("lockdownAllowlist")}
        </li>
      </ul>
      <p className="text-muted" style={{ marginBottom: 0 }}>
        {t("lockdownHonestScope")}
      </p>
    </Card>
  );
}

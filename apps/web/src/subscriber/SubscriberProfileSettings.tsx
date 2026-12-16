import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Badge, Button, Card } from "../components/ui";
import { formatDate } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { Lang } from "../i18n/translations";
import { PersonaToneSlider } from "./PersonaToneSlider";

interface MeResponse {
  user?: {
    email?: string;
    display_name?: string;
    mfa_enabled?: boolean | number;
    status?: string;
    created_at?: string;
  } | null;
  memberships?: { slug?: string; name?: string; role?: string; status?: string }[];
}

/**
 * C09: subscriber profile + language settings. Shows the /me profile and
 * memberships, and switches the UI language through the existing i18n
 * context (persisted by the provider).
 */
const SUB_ROLE_KEYS: Record<string, "subRoleOwner" | "subRoleAdmin" | "subRoleMember"> = {
  owner: "subRoleOwner",
  admin: "subRoleAdmin",
  member: "subRoleMember",
};

export function SubscriberProfileSettings() {
  const { t, lang, setLang } = useI18n();
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<MeResponse>("/me");
      setMe(res);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const user = me?.user;

  return (
    <Card
      actions={
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {t("subRefresh")}
        </Button>
      }
    >
      {error && <p className="text-danger" role="alert">{error}</p>}
      {user && (
        <div style={{ marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
            <strong dir="auto">{user.display_name || user.email || ""}</strong>
            <Badge tone={user.mfa_enabled ? "success" : "warning"}>
              {user.mfa_enabled ? t("subProfileMfaOn") : t("subProfileMfaOff")}
            </Badge>
          </div>
          <div className="text-muted" style={{ fontSize: 13 }}>
            <bdi dir="ltr">{user.email}</bdi> · {t("subProfileJoined")} {formatDate(user.created_at, lang)}
          </div>
          {me?.memberships && me.memberships.length > 0 && (
            <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap" }}>
              {me.memberships.map((m) => (
                <Badge key={`${m.slug}-${m.role}`} tone="neutral">
                  {m.name || m.slug} ({SUB_ROLE_KEYS[m.role ?? ""] ? t(SUB_ROLE_KEYS[m.role ?? ""]) : m.role})
                </Badge>
              ))}
            </div>
          )}
        </div>
      )}
      <div>
        <div style={{ marginBottom: 6 }}>{t("subProfileLanguage")}</div>
        <div style={{ display: "flex", gap: 8 }}>
          {(["ar", "en"] as Lang[]).map((l) => (
            <Button key={l} variant={lang === l ? "primary" : "secondary"} aria-pressed={lang === l} onClick={() => setLang(l)}>
              {l === "ar" ? "العربية" : "English"}
            </Button>
          ))}
        </div>
      </div>
      <PersonaToneSlider />
    </Card>
  );
}

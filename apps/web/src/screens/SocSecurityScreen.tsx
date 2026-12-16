import React, { useState } from "react";
import { versionLabel } from "../components/versionLabel";
import { apiFetch, friendlyError } from "../api/client";
import { guardedSubmit, parseBoundedAmount } from "../components/guard";
import { Badge, Button, Card, ConfirmDialog, SectionHeader, StateBanner } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { TranslationKey } from "../i18n/translations";

interface SocSecurityScreenProps {
  assets: Record<string, unknown>[];
  events: Record<string, unknown>[];
  rules: Record<string, unknown>[];
  incidents: Record<string, unknown>[];
  onReload: () => Promise<void>;
}

export const SOC_LABEL_KEYS: Record<string, TranslationKey> = {
  low: "sevLow", medium: "sevMedium", high: "sevHigh", critical: "sevCritical",
  active: "socStatusActive", revoked: "socStatusRevoked", open: "socStatusOpen", investigating: "socStatusInvestigating",
  contained: "socStatusContained", closed: "socStatusClosed",
  detected: "socStatusDetected", triaged: "socStatusTriaged", resolved: "socStatusResolved",
  domain: "socAssetTypeDomain", ip_cidr: "socAssetTypeIpCidr", service: "socAssetTypeService",
  cloud_account: "socAssetTypeCloudAccount", repository: "socAssetTypeRepository",
  preserve_evidence: "socActionPreserveEvidence", revoke_sessions: "socActionRevokeSessions",
  disable_account: "socActionDisableAccount", isolate_device: "socActionIsolateDevice",
  rotate_secret: "socActionRotateSecret",
};

/** Must equal the pattern of IncidentResponseProposeRequest.action_type in packages/contracts. */
export const SOC_RESPONSE_ACTIONS = ["preserve_evidence", "revoke_sessions", "disable_account", "isolate_device", "rotate_secret"] as const;

export function SocSecurityScreen({ assets, events, rules, incidents, onReload }: SocSecurityScreenProps) {
  const { t } = useI18n();
  const socLabel = (v: string) => (SOC_LABEL_KEYS[v] ? t(SOC_LABEL_KEYS[v]) : v);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Register Authorized Asset
  const [assetType, setAssetType] = useState("domain");
  const [identifier, setIdentifier] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [authProof, setAuthProof] = useState("");
  const [revokeTarget, setRevokeTarget] = useState<string | null>(null);

  // Ingest Security Event
  const [selectedAssetId, setSelectedAssetId] = useState("");
  const [eventType, setEventType] = useState("auth_failed_login");
  const [eventSummary, setEventSummary] = useState("");

  // Create Detection Rule
  const [ruleKey, setRuleKey] = useState("");
  const [ruleName, setRuleName] = useState("");
  const [ruleSeverity, setRuleSeverity] = useState("high");
  const [mitreTactic, setMitreTactic] = useState("Credential Access");
  const [mitreTechnique, setMitreTechnique] = useState("T1110");

  // Correlate & Propose Response
  const [incidentTitle, setIncidentTitle] = useState("");
  const [responseAction, setResponseAction] = useState<string>("revoke_sessions");
  const [responseTarget, setResponseTarget] = useState("");
  const [responseReason, setResponseReason] = useState("");
  const [lastResponseId, setLastResponseId] = useState("");

  const activeAssets = assets.filter((a) => String(a.status) === "active");
  const openIncidents = incidents.filter((i) => String(i.status) !== "closed" && String(i.status) !== "contained");

  async function handleRegisterAsset(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiFetch("/soc/assets", {
        method: "POST",
        body: JSON.stringify({
          asset_type: assetType,
          identifier,
          display_name: displayName,
          authorization_proof: authProof,
        }),
      });
      setIdentifier("");
      setDisplayName("");
      setAuthProof("");
      setStatusMsg(t("socAssetRegistered"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function confirmRevokeAsset() {
    if (!revokeTarget) return;
    setErrorMsg(null);
    try {
      await apiFetch(`/soc/assets/${revokeTarget}`, { method: "DELETE" });
      setRevokeTarget(null);
      setStatusMsg(t("socAssetRevoked"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function handleIngestEvent(e: React.FormEvent) {
    e.preventDefault();
    const targetAsset = selectedAssetId || (activeAssets[0] ? String(activeAssets[0].id) : "");
    if (!targetAsset) {
      setErrorMsg(t("socNoActiveAsset"));
      return;
    }
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiFetch("/soc/events", {
        method: "POST",
        body: JSON.stringify({
          asset_id: targetAsset,
          source: "web_soc_console",
          event_type: eventType,
          raw_summary: eventSummary,
        }),
      });
      setEventSummary("");
      setStatusMsg(t("socEventIngested"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function handleCreateRule(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiFetch("/soc/rules", {
        method: "POST",
        body: JSON.stringify({
          rule_key: ruleKey,
          name: ruleName,
          severity: ruleSeverity,
          mitre_tactic: mitreTactic,
          mitre_technique: mitreTechnique,
          condition_json: { threshold: 5, window_minutes: 10 },
        }),
      });
      setRuleKey("");
      setRuleName("");
      setStatusMsg(t("socRuleCreated"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function handleCorrelateIncident(e: React.FormEvent) {
    e.preventDefault();
    const targetAsset = selectedAssetId || (activeAssets[0] ? String(activeAssets[0].id) : "");
    if (!targetAsset) {
      setErrorMsg(t("socNoActiveAsset"));
      return;
    }
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiFetch("/soc/incidents", {
        method: "POST",
        body: JSON.stringify({
          asset_id: targetAsset,
          title: incidentTitle || undefined,
        }),
      });
      setIncidentTitle("");
      setStatusMsg(t("socIncidentCorrelated"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function handleProposeResponse(incidentId: string) {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ response_id: string }>(`/soc/incidents/${incidentId}/propose-response`, {
        method: "POST",
        body: JSON.stringify({
          action_type: responseAction,
          target_ref: responseTarget || incidentId,
          reason: responseReason || "Defensive containment requested by analyst",
        }),
      });
      setLastResponseId(res.response_id);
      setStatusMsg(t("socResponseProposed"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function handleExecuteResponse() {
    if (!lastResponseId) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiFetch(`/soc/responses/${lastResponseId}/execute`, { method: "POST" });
      setStatusMsg(t("socResponseExecuted"));
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  async function handleUpdateIncidentStatus(incidentId: string, status: string) {
    setErrorMsg(null);
    try {
      await apiFetch(`/soc/incidents/${incidentId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await onReload();
    } catch (err) {
      setErrorMsg(friendlyError(err));
    }
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <SectionHeader title={t("socTitle")} subtitle={t("socSubtitle")} />

      {statusMsg && <StateBanner tone="success" message={statusMsg} />}
      {errorMsg && <StateBanner tone="error" message={errorMsg} />}

      {/* KPI Overview */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
        <Card>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{t("socKpiAssets")}</div>
          <strong style={{ fontSize: 24 }}>{activeAssets.length}</strong>
        </Card>
        <Card>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{t("socKpiEvents")}</div>
          <strong style={{ fontSize: 24 }}>{events.length}</strong>
        </Card>
        <Card>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{t("socKpiRules")}</div>
          <strong style={{ fontSize: 24 }}>{rules.length}</strong>
        </Card>
        <Card>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{t("socKpiIncidents")}</div>
          <strong style={{ fontSize: 24 }}>{openIncidents.length}</strong>
        </Card>
      </div>

      {/* Authorized Assets */}
      <Card>
        <SectionHeader title={t("socAssetsTitle")} />
        <form onSubmit={guardedSubmit("soc:handleRegisterAsset:1", handleRegisterAsset)} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8, marginBottom: 12 }}>
          <select aria-label={t("socAssetTypeLabel")} value={assetType} onChange={(e) => setAssetType(e.target.value)} className="input">
            {["domain", "ip_cidr", "service", "cloud_account", "repository"].map((v) => (
              <option key={v} value={v}>{socLabel(v)}</option>
            ))}
          </select>
          <input className="input" aria-label={t("socAssetIdentifier")} value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder={t("socAssetIdentifier")} required />
          <input className="input" aria-label={t("socAssetDisplayName")} value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder={t("socAssetDisplayName")} required />
          <input className="input" aria-label={t("socAuthProof")} value={authProof} onChange={(e) => setAuthProof(e.target.value)} placeholder={t("socAuthProof")} required />
          <Button type="submit">{t("socRegisterAsset")}</Button>
        </form>
        {assets.length === 0 ? (
          <p className="muted-text">{t("emptyAssets")}</p>
        ) : (
          <div style={{ display: "grid", gap: 8 }}>
            {assets.map((a) => (
              <div key={String(a.id)} style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8, padding: 8, border: "1px solid var(--border-subtle)", borderRadius: 8 }}>
                <div>
                  <strong dir="auto">{String(a.display_name)}</strong> ({String(a.asset_type)}: {String(a.identifier)})
                  <div style={{ fontSize: 12, color: "var(--text-secondary)" }} dir="auto">{String(a.authorization_proof)}</div>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <Badge tone={String(a.status) === "active" ? "success" : "danger"}>{socLabel(String(a.status))}</Badge>
                  {String(a.status) === "active" && (
                    <Button variant="danger" onClick={() => setRevokeTarget(String(a.id))}>{t("socRevokeAsset")}</Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Events & Rules */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
        <Card>
          <SectionHeader title={t("socEventsTitle")} />
          <form onSubmit={guardedSubmit("soc:handleIngestEvent:2", handleIngestEvent)} style={{ display: "grid", gap: 8, marginBottom: 12 }}>
            <select className="input" aria-label={t("socEventAssetLabel")} value={selectedAssetId} onChange={(e) => setSelectedAssetId(e.target.value)}>
              <option value="">{t("socSelectAsset")}</option>
              {activeAssets.map((a) => (
                <option key={String(a.id)} value={String(a.id)}>{String(a.display_name)}</option>
              ))}
            </select>
            <input className="input" aria-label={t("socEventTypeLabel")} value={eventType} onChange={(e) => setEventType(e.target.value)} placeholder={t("socEventTypeLabel")} dir="ltr" required />
            <input className="input" aria-label={t("socEventSummary")} value={eventSummary} onChange={(e) => setEventSummary(e.target.value)} placeholder={t("socEventSummary")} required />
            <Button type="submit">{t("socIngestEvent")}</Button>
          </form>
          {events.slice(0, 10).map((ev) => (
            <div key={String(ev.id)} style={{ padding: 8, borderBottom: "1px solid var(--border-subtle)", fontSize: 13 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <strong dir="auto">{String(ev.event_type)}</strong>
                <Badge tone={String(ev.severity) === "critical" || String(ev.severity) === "high" ? "danger" : "neutral"}>{socLabel(String(ev.severity))}</Badge>
              </div>
              <div dir="auto">{String(ev.raw_summary)}</div>
              <div style={{ fontSize: 11, color: "var(--text-secondary)" }} dir="ltr">
                MITRE: {String(ev.mitre_tactic || "-")} / {String(ev.mitre_technique || "-")}
              </div>
            </div>
          ))}
        </Card>

        <Card>
          <SectionHeader title={t("socRulesTitle")} />
          <form onSubmit={guardedSubmit("soc:handleCreateRule:3", handleCreateRule)} style={{ display: "grid", gap: 8, marginBottom: 12 }}>
            <input className="input" aria-label={t("socRuleKeyLabel")} dir="ltr" value={ruleKey} onChange={(e) => setRuleKey(e.target.value)} placeholder={t("socRuleKeyLabel")} required />
            <input className="input" aria-label={t("socRuleName")} value={ruleName} onChange={(e) => setRuleName(e.target.value)} placeholder={t("socRuleName")} required />
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
              <select className="input" aria-label={t("socRuleSeverity")} value={ruleSeverity} onChange={(e) => setRuleSeverity(e.target.value)}>
                {["low", "medium", "high", "critical"].map((sev) => (
                  <option key={sev} value={sev}>{socLabel(sev)}</option>
                ))}
              </select>
              <input className="input" aria-label={t("socTacticLabel")} value={mitreTactic} onChange={(e) => setMitreTactic(e.target.value)} placeholder={t("socTacticLabel")} />
              <input className="input" aria-label={t("socTechniqueLabel")} value={mitreTechnique} onChange={(e) => setMitreTechnique(e.target.value)} placeholder={t("socTechniqueLabel")} />
            </div>
            <Button type="submit">{t("socCreateRule")}</Button>
          </form>
          {rules.map((r) => (
            <div key={String(r.id)} style={{ padding: 8, borderBottom: "1px solid var(--border-subtle)", fontSize: 13 }}>
              <strong dir="auto">{String(r.name)}</strong> <bdi dir="ltr">{versionLabel(r.version)}</bdi> — <Badge tone="neutral">{socLabel(String(r.severity))}</Badge>
              <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                {String(r.mitre_tactic || "-")} · {String(r.mitre_technique || "-")}
              </div>
            </div>
          ))}
        </Card>
      </div>

      {/* Incidents & Human-Approved Responses */}
      <Card>
        <SectionHeader title={t("socIncidentsTitle")} />
        <form onSubmit={guardedSubmit("soc:handleCorrelateIncident:4", handleCorrelateIncident)} style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
          <input className="input" required aria-label={t("socIncidentTitleLabel")} value={incidentTitle} onChange={(e) => setIncidentTitle(e.target.value)} placeholder={t("socIncidentTitlePlaceholder")} style={{ flex: 1 }} />
          <Button type="submit">{t("socRunCorrelation")}</Button>
        </form>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8, marginBottom: 12 }}>
          <select className="input" aria-label={t("socResponseActionLabel")} value={responseAction} onChange={(e) => setResponseAction(e.target.value)}>
            {SOC_RESPONSE_ACTIONS.map((v) => (
              <option key={v} value={v}>{socLabel(v)}</option>
            ))}
          </select>
          <input className="input" aria-label={t("socResponseTarget")} value={responseTarget} onChange={(e) => setResponseTarget(e.target.value)} placeholder={t("socResponseTarget")} />
          <input className="input" aria-label={t("socResponseReason")} value={responseReason} onChange={(e) => setResponseReason(e.target.value)} placeholder={t("socResponseReason")} />
          {lastResponseId && (
            <Button variant="primary" onClick={handleExecuteResponse}>{t("socExecuteApproved")}</Button>
          )}
        </div>

        {incidents.length === 0 ? (
          <p className="muted-text">{t("emptyIncidents")}</p>
        ) : (
          <div style={{ display: "grid", gap: 8 }}>
            {incidents.map((inc) => (
              <div key={String(inc.id)} style={{ padding: 10, border: "1px solid var(--border-subtle)", borderRadius: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <div>
                    <strong dir="auto">{String(inc.title)}</strong>
                    <div style={{ fontSize: 12, color: "var(--text-secondary)" }} dir="auto">{String(inc.summary)}</div>
                  </div>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    <Badge tone={String(inc.severity) === "critical" || String(inc.severity) === "high" ? "danger" : "warning"}>{socLabel(String(inc.severity))}</Badge>
                    <Badge tone="neutral">{socLabel(String(inc.status))}</Badge>
                    <Button variant="secondary" onClick={() => handleProposeResponse(String(inc.id))}>{t("socProposeResponse")}</Button>
                    <Button variant="secondary" onClick={() => handleUpdateIncidentStatus(String(inc.id), "closed")}>{t("socCloseIncident")}</Button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(revokeTarget)}
        title={t("confirmSensitiveTitle")}
        message={t("confirmRevokeAssetMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onConfirm={confirmRevokeAsset}
        onCancel={() => setRevokeTarget(null)}
      />
    </div>
  );
}

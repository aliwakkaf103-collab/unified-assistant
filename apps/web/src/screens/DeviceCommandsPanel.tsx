import React, { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, apiFetch, friendlyError } from "../api/client";
import { guardedSubmit } from "../components/guard";
import { Badge, Button, Card, ConfirmDialog, StateBanner } from "../components/ui";
import { SoonTag } from "../components/Soon";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { TranslationKey } from "../i18n/translations";
import { buildPayload, payloadFieldsFor } from "./deviceCommandPayload";
import { QUICK_ACTIONS } from "./quickPhoneActions";

// Phone control ops 13/14: queue allowlisted commands to an enrolled device and
// decide approvals. Anything touching messages/calls/payments stays in
// pending_approval until someone with approval:decide approves it here.

type Row = Record<string, unknown>;

type AllowlistItem = { kind: string; risk: string; description: string; requires_approval: boolean };

export const COMMAND_STATUS_KEYS: Record<string, TranslationKey> = {
  pending_approval: "cmdStatusPendingApproval",
  queued: "cmdStatusQueued",
  delivered: "cmdStatusDelivered",
  done: "cmdStatusDone",
  failed: "cmdStatusFailed",
  expired: "cmdStatusExpired",
  rejected: "cmdStatusRejected",
};

const STATUS_TONES: Record<string, "neutral" | "success" | "warning" | "danger"> = {
  pending_approval: "warning",
  queued: "neutral",
  delivered: "warning",
  done: "success",
  failed: "danger",
  expired: "danger",
  rejected: "danger",
};

/** Revoked devices can never receive commands, so they must not be offered in the device picker. */
export function selectableDevices(rows: Row[]): Row[] {
  return rows.filter((d) => String(d.status) !== "revoked");
}

/** Keep the current pick while it is still selectable; otherwise fall back to the first selectable device. */
export function pickDeviceId(cur: string, rows: Row[]): string {
  if (cur && rows.some((d) => String(d.id) === cur)) return cur;
  return rows.length > 0 ? String(rows[0].id) : "";
}

export function commandStatusLabel(t: (k: TranslationKey) => string, status: unknown): string {
  const key = COMMAND_STATUS_KEYS[String(status)];
  return key ? t(key) : String(status ?? "");
}

function resultText(c: Row): string {
  const r = c.result;
  if (r == null) return "";
  if (typeof r === "string") return r;
  try {
    return JSON.stringify(r);
  } catch {
    return "";
  }
}

export function DeviceCommandList({
  commands,
  lang,
  onDecide,
  soon = false,
}: {
  commands: Row[];
  lang: "ar" | "en";
  onDecide: (id: string, decision: "approved" | "rejected") => void;
  soon?: boolean;
}) {
  const { t } = useI18n();
  if (commands.length === 0) return <p className="muted-text">{t("deviceCommandEmpty")}</p>;
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">{t("deviceCommandColCommand")}</th>
            <th scope="col">{t("deviceCommandColStatus")}</th>
            <th scope="col">{t("deviceCommandColResult")}</th>
            <th scope="col">{t("deviceCommandColTime")}</th>
            <th scope="col">{t("deviceCommandColActions")}</th>
          </tr>
        </thead>
        <tbody>
          {commands.map((c) => (
            <tr key={String(c.id)}>
              <td data-label={t("deviceCommandColCommand")} dir="ltr">{String(c.kind)}</td>
              <td data-label={t("deviceCommandColStatus")}>
                <Badge tone={STATUS_TONES[String(c.status)] ?? "neutral"}>{commandStatusLabel(t, c.status)}</Badge>
              </td>
              <td data-label={t("deviceCommandColResult")} dir="auto">{resultText(c)}</td>
              <td data-label={t("deviceCommandColTime")} dir={lang === "ar" ? "rtl" : "ltr"}>{formatDateTime(c.completed_at ?? c.delivered_at ?? c.created_at, lang)}</td>
              <td data-label={t("deviceCommandColActions")}>
                {c.status === "pending_approval" && (
                  <span style={{ display: "inline-flex", gap: 6 }}>
                    <Button className="btn btn-primary btn-mini" disabled={soon} aria-label={`${t("approve")}: ${String(c.kind)}`} onClick={() => onDecide(String(c.id), "approved")}>{t("approve")}</Button>
                    <Button variant="secondary" className="btn btn-secondary btn-mini" disabled={soon} aria-label={`${t("reject")}: ${String(c.kind)}`} onClick={() => onDecide(String(c.id), "rejected")}>{t("reject")}</Button>
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Changes whenever the enrolled/revoked device set changes, so the panel can re-read /devices on its own. */
export function deviceSetKey(rows: Row[]): string {
  return rows.map((d) => `${String(d.id)}:${String(d.status)}`).join("|");
}

export function DeviceCommandsPanel({ refreshKey, soon = false }: { refreshKey?: string; soon?: boolean } = {}) {
  const { t, lang } = useI18n();
  const [devices, setDevices] = useState<Row[]>([]);
  const [allowlist, setAllowlist] = useState<AllowlistItem[]>([]);
  const [deviceId, setDeviceId] = useState("");
  const [kind, setKind] = useState("");
  const [payloadValues, setPayloadValues] = useState<Record<string, string>>({});
  const [commands, setCommands] = useState<Row[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [readForbidden, setReadForbidden] = useState(false);
  const [pendingDecision, setPendingDecision] = useState<{ id: string; decision: "approved" | "rejected" } | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([
      apiFetch<{ items: Row[] }>("/devices"),
      apiFetch<{ items: AllowlistItem[] }>("/device-commands/allowlist"),
    ])
      .then(([devs, allow]) => {
        if (!alive) return;
        const usable = selectableDevices(devs.items);
        setDevices(usable);
        setAllowlist(allow.items);
        setDeviceId((cur) => pickDeviceId(cur, usable));
        if (allow.items.length > 0) setKind((cur) => cur || allow.items[0].kind);
      })
      .catch((err) => {
        if (!alive) return;
        if (err instanceof ApiClientError && err.status === 403) setReadForbidden(true);
        else setError(friendlyError(err));
      });
    return () => {
      alive = false;
    };
  }, []);

  const reloadCommands = useCallback(async (id: string) => {
    if (!id) return;
    try {
      const r = await apiFetch<{ items: Row[] }>(`/devices/${id}/commands`);
      setCommands(r.items);
    } catch (err) {
      setCommands([]);
      setError(friendlyError(err));
    }
  }, []);

  useEffect(() => {
    void reloadCommands(deviceId);
  }, [deviceId, reloadCommands]);

  const refreshAll = async () => {
    try {
      const devs = await apiFetch<{ items: Row[] }>("/devices");
      const usable = selectableDevices(devs.items);
      const nextId = pickDeviceId(deviceId, usable);
      setDevices(usable);
      setDeviceId(nextId);
      if (nextId === deviceId) await reloadCommands(nextId);
      else if (!nextId) setCommands([]);
    } catch (err) {
      setError(friendlyError(err));
    }
  };

  // Enrolling (or revoking) a device elsewhere on the screen refreshes this list without a manual Refresh.
  const firstKey = useRef(true);
  useEffect(() => {
    if (firstKey.current) {
      firstKey.current = false;
      return;
    }
    void refreshAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshKey]);

  const selected = allowlist.find((a) => a.kind === kind);
  const [quickText, setQuickText] = useState("");
  const [nlText, setNlText] = useState("");
  const [nlBusy, setNlBusy] = useState(false);
  const [nlPlan, setNlPlan] = useState<{ say: string; steps: { kind: string; status: string; reason?: string | null }[] } | null>(null);

  const runNl = async () => {
    const text = nlText.trim();
    if (!deviceId || !text || nlBusy) return;
    setError(null);
    setNotice(null);
    setNlBusy(true);
    try {
      const r = await apiFetch<{ say: string; steps: { kind: string; status: string; reason?: string | null }[] }>(`/devices/${deviceId}/nl-plan`, { method: "POST", body: JSON.stringify({ text }) });
      setNlPlan(r);
      setNlText("");
      await reloadCommands(deviceId);
      window.setTimeout(() => void reloadCommands(deviceId), 12000);
      window.setTimeout(() => void reloadCommands(deviceId), 24000);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setNlBusy(false);
    }
  };

  const sendQuick = async (action: (typeof QUICK_ACTIONS)[number]) => {
    if (!deviceId) return;
    setError(null);
    setNotice(null);
    const payload = action.payload(quickText);
    if (!payload) {
      setError(t("quickNeedText"));
      return;
    }
    try {
      const r = await apiFetch<Row>(`/devices/${deviceId}/commands`, { method: "POST", body: JSON.stringify({ kind: action.kind, payload }) });
      setNotice(r.status === "pending_approval" ? t("deviceCommandAwaitingApproval") : t("quickSent").replace("{label}", t(action.label)));
      await reloadCommands(deviceId);
      // The phone polls about every 10 s: refresh twice so the done/failed result shows without a manual click.
      window.setTimeout(() => void reloadCommands(deviceId), 12000);
      window.setTimeout(() => void reloadCommands(deviceId), 24000);
    } catch (err) {
      setError(friendlyError(err));
    }
  };

  return (
    <Card
      title={t("deviceCommandsTitle")}
      actions={<span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>{soon && <SoonTag />}<button type="button" className="link-btn" disabled={soon} onClick={() => void refreshAll()}>{t("refresh")}</button></span>}
    >
      {error && <StateBanner tone="error" message={error} />}
      {notice && <StateBanner tone="info" message={notice} />}
      {readForbidden && <p className="muted-text" role="status">{t("deviceCommandNoPermission")}</p>}
      {!readForbidden && (
        <>
          <div role="group" aria-label={t("nlTitle")} style={{ marginBottom: 12 }}>
            <strong>{t("nlTitle")}</strong>
            <p className="muted-text" style={{ margin: "4px 0" }}>{t("nlHint")}</p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <input className="input" disabled={soon || nlBusy} style={{ flex: "1 1 260px" }} aria-label={t("nlTitle")} placeholder={t("nlPlaceholder")} maxLength={500} dir="auto" value={nlText} onChange={(e) => setNlText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void runNl(); } }} />
              <Button type="button" disabled={soon || nlBusy || !deviceId || !nlText.trim()} onClick={() => void runNl()}>{nlBusy ? t("nlThinking") : t("nlRun")}</Button>
            </div>
            {nlPlan && (
              <div role="status" style={{ marginTop: 8 }}>
                {nlPlan.say && <p dir="auto" style={{ margin: "4px 0" }}>{nlPlan.say}</p>}
                {nlPlan.steps.length === 0 && <p className="muted-text">{t("nlNoSteps")}</p>}
                <ul style={{ margin: 0, paddingInlineStart: 20 }}>
                  {nlPlan.steps.map((st, i) => (
                    <li key={i} dir="ltr">{st.kind} · {st.status === "pending_approval" ? t("nlNeedsConfirm") : st.status === "queued" ? t("cmdStatusQueued") : `${t("cmdStatusRejected")}${st.reason ? ` (${st.reason})` : ""}`}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          <div role="group" aria-label={t("quickTitle")} style={{ marginBottom: 12 }}>
            <strong>{t("quickTitle")}</strong>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "8px 0" }}>
              {QUICK_ACTIONS.map((a) => (
                <Button key={a.id} type="button" variant="secondary" disabled={soon || !deviceId} onClick={() => void sendQuick(a)}>{t(a.label)}</Button>
              ))}
            </div>
            <input className="input" disabled={soon} style={{ width: "100%" }} aria-label={t("quickTextPlaceholder")} placeholder={t("quickTextPlaceholder")} maxLength={300} dir="auto" value={quickText} onChange={(e) => setQuickText(e.target.value)} />
          </div>
          <form
            onSubmit={guardedSubmit("device-cmd:queue", async (e) => {
              e.preventDefault();
              if (!deviceId || !kind) return;
              setError(null);
              setNotice(null);
              const built = buildPayload(kind, payloadValues);
              if (!built.ok) {
                setError(t("cmdPayloadInvalid").replace("{field}", t(built.field.label)));
                return;
              }
              try {
                const r = await apiFetch<Row>(`/devices/${deviceId}/commands`, { method: "POST", body: JSON.stringify({ kind, payload: built.payload }) });
                setNotice(r.status === "pending_approval" ? t("deviceCommandAwaitingApproval") : t("deviceCommandQueued"));
                await reloadCommands(deviceId);
              } catch (err) {
                setError(friendlyError(err));
              }
            })}
            style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}
          >
            <select className="input" disabled={soon} style={{ flex: "1 1 160px" }} aria-label={t("deviceCommandDevice")} value={deviceId} onChange={(e) => setDeviceId(e.target.value)}>
              {devices.map((d) => (
                <option key={String(d.id)} value={String(d.id)}>{String(d.device_name)}</option>
              ))}
            </select>
            <select className="input" disabled={soon} style={{ flex: "1 1 180px" }} aria-label={t("deviceCommandLabel")} value={kind} onChange={(e) => { setKind(e.target.value); setPayloadValues({}); }} dir="ltr">
              {allowlist.map((a) => (
                <option key={a.kind} value={a.kind}>{a.kind}</option>
              ))}
            </select>
            {payloadFieldsFor(kind).map((f) =>
              f.type === "bool" ? (
                <select key={f.name} className="input" disabled={soon} style={{ flex: "1 1 140px" }} aria-label={t(f.label)} value={payloadValues[f.name] ?? ""} onChange={(e) => setPayloadValues((v) => ({ ...v, [f.name]: e.target.value }))}>
                  <option value="">{t(f.label)}</option>
                  <option value="true">{t("cmdPayloadTorchOn")}</option>
                  <option value="false">{t("cmdPayloadTorchOff")}</option>
                </select>
              ) : (
                <input key={f.name} className="input" disabled={soon} style={{ flex: "1 1 180px" }} aria-label={t(f.label)} placeholder={t(f.label)} maxLength={f.max} inputMode={f.type === "int" ? "numeric" : undefined} dir={f.ltr ? "ltr" : "auto"} value={payloadValues[f.name] ?? ""} onChange={(e) => setPayloadValues((v) => ({ ...v, [f.name]: e.target.value }))} />
              ),
            )}
            <Button type="submit" disabled={soon || !deviceId || !kind}>{t("deviceCommandQueue")}</Button>
            {selected?.requires_approval && <span style={{ alignSelf: "center", display: "inline-flex" }}><Badge tone="warning">{t("deviceCommandNeedsApproval")}</Badge></span>}
          </form>
          <DeviceCommandList commands={commands} lang={lang} soon={soon} onDecide={(id, decision) => setPendingDecision({ id, decision })} />
        </>
      )}
      <ConfirmDialog
        open={pendingDecision !== null}
        title={pendingDecision?.decision === "rejected" ? t("deviceCommandRejectTitle") : t("deviceCommandApproveTitle")}
        message={pendingDecision?.decision === "approved" ? t("deviceCommandApproveMsg") : t("deviceCommandRejectMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setPendingDecision(null)}
        onConfirm={async () => {
          if (!pendingDecision) return;
          const action = pendingDecision;
          setPendingDecision(null);
          setError(null);
          try {
            await apiFetch(`/device-commands/${action.id}/decision`, {
              method: "POST",
              body: JSON.stringify({ decision: action.decision, reason: action.decision }),
            });
            await reloadCommands(deviceId);
          } catch (err) {
            setError(friendlyError(err));
          }
        }}
      />
    </Card>
  );
}

import React, { useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Badge, Button, ConfirmDialog, StateBanner } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { takePendingDraft } from "./pendingDraft";
import { FoundryError, Plan, SAFE_TOOLS, errorText, parseManifest, sha256Hex, stepStatusKey } from "./foundryUtils";

type Hist = { version_no: number; note: string; created_at: string };
type Change = { path: string; change: "added" | "removed" | "changed"; before: unknown; after: unknown };

const show = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));

/**
 * Skill foundry ops 1+2. Guided flow: describe -> review manifest (coded AR/EN errors) -> save ->
 * dry-run (a plan, nothing runs) -> test -> publish (creates version N). History: diff + rollback.
 * Editing a saved manifest resets approval server-side; the UI says so before saving.
 */
export function SkillFoundryPanel({ skills, onReload }: { skills: Record<string, unknown>[]; onReload: () => Promise<void> }) {
  const { t, lang } = useI18n();
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [tools, setTools] = useState<string[]>(["knowledge_search"]);
  const [manifestText, setManifestText] = useState("");
  const [skillId, setSkillId] = useState("");
  const [skillName, setSkillName] = useState("");
  const [status, setStatus] = useState("");
  const [errors, setErrors] = useState<FoundryError[]>([]);
  const [valid, setValid] = useState(false);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [hist, setHist] = useState<Hist[]>([]);
  const [diffFrom, setDiffFrom] = useState("");
  const [diffTo, setDiffTo] = useState("");
  const [changes, setChanges] = useState<Change[] | null>(null);
  const [restore, setRestore] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // Prefill from "Make this a skill" in the chat screen. A draft only: nothing is saved until the user saves.
  useEffect(() => {
    const d = takePendingDraft();
    if (!d) return;
    setName(d.name);
    setDesc(String(d.manifest.description || ""));
    setManifestText(JSON.stringify(d.manifest, null, 2));
    setSkillName(String(d.manifest.skill_id || d.name));
    setErrors(d.validation_errors);
    setValid(d.validation_errors.length === 0);
    setMsg(t("sfFromChat") + (d.dropped_tools.length ? " " + t("sfDroppedTools").replace("{tools}", d.dropped_tools.join(", ")) : ""));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const run = async (fn: () => Promise<void>) => {
    setErr(null);
    setMsg(null);
    try {
      await fn();
    } catch (e) {
      setErr(friendlyError(e));
    }
  };

  const loadHistory = async (id: string) => {
    const r = await apiFetch<{ items: Hist[] }>(`/skills/${id}/history`);
    setHist(r.items);
    setChanges(null);
    setDiffTo(r.items[0] ? String(r.items[0].version_no) : "");
    setDiffFrom(r.items[1] ? String(r.items[1].version_no) : "");
  };

  const build = () =>
    run(async () => {
      const d = await apiFetch<{ manifest: Record<string, unknown>; validation_errors: FoundryError[] }>("/skills/draft", {
        method: "POST",
        body: JSON.stringify({ name, description: desc, wanted_tools: tools }),
      });
      setSkillId("");
      setStatus("");
      setPlan(null);
      setHist([]);
      setManifestText(JSON.stringify(d.manifest, null, 2));
      setSkillName(String(d.manifest.skill_id || ""));
      setErrors(d.validation_errors);
      setValid(d.validation_errors.length === 0);
    });

  const validate = async (): Promise<Record<string, unknown> | null> => {
    const m = parseManifest(manifestText);
    if (!m) {
      setErrors([{ code: "BAD_JSON", field: "manifest", message: "", items: [] }]);
      setValid(false);
      return null;
    }
    const r = await apiFetch<{ valid: boolean; errors: FoundryError[] }>("/skills/validate", { method: "POST", body: JSON.stringify({ manifest: m }) });
    setErrors(r.errors);
    setValid(r.valid);
    return r.valid ? m : null;
  };

  const save = () =>
    run(async () => {
      const m = await validate();
      if (!m) return;
      if (skillId) {
        const r = await apiFetch<{ approval_status: string }>(`/skills/${skillId}`, { method: "PATCH", body: JSON.stringify({ manifest: m, description: String(m.description || desc) }) });
        setStatus(r.approval_status);
        setMsg(t("sfSaved"));
      } else {
        const checksum = await sha256Hex(manifestText);
        const r = await apiFetch<{ id: string; approval_status: string }>("/skills", {
          method: "POST",
          body: JSON.stringify({ name: skillName, description: String(m.description || desc), manifest: m, checksum, risk_level: "low" }),
        });
        setSkillId(r.id);
        setStatus(r.approval_status);
        setMsg(t("sfSaved"));
      }
      setPlan(null);
      await onReload();
    });

  const open = (id: string) =>
    run(async () => {
      const s = await apiFetch<Record<string, unknown>>(`/skills/${id}`);
      const m = typeof s.manifest === "string" ? parseManifest(s.manifest) || {} : (s.manifest as Record<string, unknown>) || {};
      setSkillId(id);
      setSkillName(String(s.name));
      setDesc(String(s.description || ""));
      setStatus(String(s.approval_status));
      setManifestText(JSON.stringify(m, null, 2));
      setErrors([]);
      setValid(false);
      setPlan(null);
      await loadHistory(id);
    });

  const dryRun = () =>
    run(async () => {
      setPlan(await apiFetch<Plan>(`/skills/${skillId}/dry-run`, { method: "POST", body: JSON.stringify({ inputs: {} }) }));
    });

  const test = () =>
    run(async () => {
      const r = await apiFetch<{ approval_status: string }>(`/skills/${skillId}/test`, { method: "POST" });
      setStatus(r.approval_status);
      setMsg(t("sfTested"));
      await onReload();
    });

  const publish = () =>
    run(async () => {
      const r = await apiFetch<{ version_no: number }>(`/skills/${skillId}/publish`, { method: "POST" });
      setStatus("published");
      setMsg(t("sfPublished").replace("{n}", String(r.version_no)));
      await loadHistory(skillId);
      await onReload();
    });

  const compare = () =>
    run(async () => {
      const r = await apiFetch<{ changes: Change[] }>(`/skills/${skillId}/diff?from=${encodeURIComponent(diffFrom)}&to=${encodeURIComponent(diffTo)}`);
      setChanges(r.changes);
    });

  const rollback = (to?: number) =>
    run(async () => {
      const r = await apiFetch<{ restored_version: number; version_no: number }>(`/skills/${skillId}/rollback`, { method: "POST", body: JSON.stringify(to ? { to_version: to } : {}) });
      setStatus("published");
      setMsg(t("sfRolledBack").replace("{from}", String(r.restored_version)).replace("{n}", String(r.version_no)));
      await open(skillId);
      await onReload();
    });

  const canTest = !!skillId && (status === "draft" || status === "tested" || status === "rejected");
  const canPublish = !!skillId && (status === "tested" || status === "approved");
  const versionOpts = ["draft", ...hist.map((h) => String(h.version_no))];

  return (
    <section aria-label={t("sfTitle")} style={{ marginTop: 12, padding: 8, borderTop: "1px solid var(--border, #ddd)" }}>
      <h3>{t("sfTitle")}</h3>
      {err && <StateBanner tone="error" message={err} onDismiss={() => setErr(null)} dismissLabel={t("dismissBanner")} />}
      {msg && <StateBanner tone="success" message={msg} />}

      {skills.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 8 }}>
          <span>{t("sfOpenExisting")}:</span>
          {skills.map((s) => (
            <Button key={String(s.id)} variant="secondary" onClick={() => open(String(s.id))}>
              <span dir="auto">{String(s.name)}</span>
            </Button>
          ))}
        </div>
      )}

      <h4>{t("sfStep1")}</h4>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <label>
          {t("sfName")}
          <input className="input" dir="auto" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          {t("sfDescription")}
          <textarea className="textarea" dir="auto" value={desc} maxLength={5000} onChange={(e) => setDesc(e.target.value)} />
        </label>
        <fieldset style={{ border: 0, padding: 0 }}>
          <legend>{t("sfTools")}</legend>
          {SAFE_TOOLS.map((tool) => (
            <label key={tool} className="sf-tool-row" style={{ marginInlineEnd: 12 }}>
              <input type="checkbox" checked={tools.includes(tool)} onChange={(e) => setTools(e.target.checked ? [...tools, tool] : tools.filter((x) => x !== tool))} /> <span dir="ltr">{tool}</span>
            </label>
          ))}
        </fieldset>
        <div>
          <Button disabled={name.trim().length < 2} onClick={build}>{t("sfBuild")}</Button>
        </div>
      </div>

      {manifestText && (
        <>
          <h4>{t("sfStep2")}</h4>
          <p>{skillId ? <Badge>{status}</Badge> : null} {skillId && status !== "draft" ? <small>{t("sfEditResets")}</small> : null}</p>
          <textarea className="textarea" dir="ltr" aria-label={t("sfManifest")} rows={14} value={manifestText} onChange={(e) => { setManifestText(e.target.value); setValid(false); }} />
          {errors.length > 0 && (
            <ul role="alert" aria-label={t("sfErrorsTitle")}>
              {errors.map((e, i) => (
                <li key={`${e.code}-${i}`}>{errorText(t, e)}</li>
              ))}
            </ul>
          )}
          {valid && <p role="status">{t("sfValid")}</p>}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            <Button variant="secondary" onClick={() => run(async () => { await validate(); })}>{t("sfValidate")}</Button>
            <Button onClick={save}>{skillId ? t("sfUpdateDraft") : t("sfSaveDraft")}</Button>
          </div>
        </>
      )}

      {skillId && (
        <>
          <h4>{t("sfStep3")}</h4>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            <Button variant="secondary" onClick={dryRun}>{t("sfDryRun")}</Button>
            <Button variant="secondary" disabled={!canTest} onClick={test}>{t("sfRunTest")}</Button>
            <Button disabled={!canPublish} onClick={publish}>{t("sfPublish")}</Button>
          </div>
          {plan && (
            <div role="region" aria-label={t("sfPlanTitle")} style={{ marginTop: 8 }}>
              <strong>{t("sfPlanTitle")}</strong> <Badge>{plan.ok ? t("sfPlanOk") : t("sfPlanBlocked")}</Badge>
              <p><small>{t("sfNotExecuted")} {plan.adapter_ready ? t("sfAdapterOn") : t("sfAdapterOff")}</small></p>
              <ol>
                {plan.steps.map((s) => (
                  <li key={s.index}><span dir="ltr">{s.tool || "?"}</span> — {t(stepStatusKey(s.status))}</li>
                ))}
              </ol>
              {!plan.egress.allowed && <p role="alert">{t("sfEgressDenied").replace("{host}", plan.egress.host)}</p>}
              {plan.errors.length > 0 && <ul>{plan.errors.map((e, i) => <li key={`${e.code}-${i}`}>{errorText(t, e)}</li>)}</ul>}
              <p><small>{t("sfBudget")}: {String(plan.budget_max_cost_usd)} {t("unitUsd")} · {t("sfTimeout")}: {String(plan.timeout_s)} {t("unitSecondsShort")}</small></p>
            </div>
          )}

          <h4>{t("sfHistory")}</h4>
          {hist.length === 0 ? (
            <p>{t("sfNoHistory")}</p>
          ) : (
            <>
              <ul>
                {hist.map((h, idx) => (
                  <li key={h.version_no} style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                    <strong dir="ltr">v{h.version_no}</strong> {idx === 0 && <Badge>{t("sfCurrent")}</Badge>} <small dir="auto">{h.note}</small> <small>{formatDateTime(h.created_at, lang)}</small>
                    {idx > 0 && <Button variant="secondary" onClick={() => setRestore(h.version_no)}>{t("sfRestore")}</Button>}
                  </li>
                ))}
              </ul>
              {hist.length > 1 && <Button variant="secondary" onClick={() => setRestore(hist[1].version_no)}>{t("sfRollbackPrev")}</Button>}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", marginTop: 8 }}>
                <label>{t("sfDiffFrom")} <select value={diffFrom} onChange={(e) => setDiffFrom(e.target.value)}>{versionOpts.map((v) => <option key={v} value={v}>{v === "draft" ? t("sfWorkingCopy") : `v${v}`}</option>)}</select></label>
                <label>{t("sfDiffTo")} <select value={diffTo} onChange={(e) => setDiffTo(e.target.value)}>{versionOpts.map((v) => <option key={v} value={v}>{v === "draft" ? t("sfWorkingCopy") : `v${v}`}</option>)}</select></label>
                <Button variant="secondary" disabled={!diffFrom || !diffTo} onClick={compare}>{t("sfCompare")}</Button>
              </div>
              {changes && (changes.length === 0 ? <p>{t("sfNoChanges")}</p> : (
                <table aria-label={t("sfDiffTitle")}>
                  <tbody>
                    {changes.map((c) => (
                      <tr key={c.path}>
                        <td dir="ltr">{c.path}</td>
                        <td><Badge>{t(c.change === "added" ? "sfAdded" : c.change === "removed" ? "sfRemoved" : "sfChanged")}</Badge></td>
                        <td dir="ltr">{c.change !== "added" ? show(c.before) : ""}</td>
                        <td dir="ltr">{c.change !== "removed" ? show(c.after) : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ))}
            </>
          )}
        </>
      )}
      <ConfirmDialog
        open={restore !== null}
        title={t("sfRestore")}
        message={restore === null ? "" : t("sfRestoreConfirm").replace("{n}", String(restore))}
        confirmLabel={t("sfRestore")}
        cancelLabel={t("cancel")}
        onConfirm={async () => { const v = restore; setRestore(null); if (v) await rollback(v); }}
        onCancel={() => setRestore(null)}
      />
    </section>
  );
}

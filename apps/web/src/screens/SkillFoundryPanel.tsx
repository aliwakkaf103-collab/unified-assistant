import React, { useCallback, useEffect, useState } from "react";
import { ApiClientError, apiFetch, friendlyError } from "../api/client";
import { Badge, Button, StateBanner } from "../components/ui";
import { SoonTag } from "../components/Soon";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import type { Lang } from "../i18n/translations";
import { failureReasonLabel, SKILL_FOUNDRY_COPY, statusLabel } from "./skillFoundryCopy";

export type Quota = { limit: number; used: number; remaining: number; resets_at: string };
export type SkillTemplate = {
  key: string;
  name_en: string;
  name_ar: string;
  description_en: string;
  description_ar: string;
  input_hint_en: string;
  input_hint_ar: string;
  max_input_chars: number;
};
export type SkillRun = {
  id: string;
  template_key: string | null;
  skill_name: string;
  status: string;
  error_detail: string | null;
  duration_ms: number;
  created_at: string;
  input_preview: string;
  output_text: string;
};

const TONE: Record<string, "success" | "danger" | "warning"> = { completed: "success", failed: "danger", running: "warning" };

export function QuotaLine({ quota, lang }: { quota: Quota | null; lang: Lang }) {
  if (!quota) return null;
  const c = SKILL_FOUNDRY_COPY[lang];
  return (
    <p className="muted-text" style={{ margin: "4px 0" }}>
      {c.quotaLabel}: <strong dir="ltr">{quota.used}/{quota.limit}</strong>
    </p>
  );
}

export function RunHistoryList({ runs, lang, templates }: { runs: SkillRun[]; lang: Lang; templates: SkillTemplate[] }) {
  const c = SKILL_FOUNDRY_COPY[lang];
  if (runs.length === 0) return <p className="muted-text">{c.historyEmpty}</p>;
  return (
    <div>
      {runs.map((r) => {
        const tpl = templates.find((x) => x.key === r.template_key);
        const name = tpl ? (lang === "ar" ? tpl.name_ar : tpl.name_en) : r.skill_name;
        return (
          <div key={r.id} style={{ padding: 10, borderBottom: "1px solid var(--border-subtle)", overflowWrap: "anywhere" }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", justifyContent: "space-between" }}>
              <span dir="auto"><strong>{name}</strong> <Badge tone={TONE[r.status] || "neutral"}>{statusLabel(lang, r.status)}</Badge></span>
              <span style={{ color: "var(--text-secondary)", fontSize: 13 }}>
                {formatDateTime(r.created_at, lang)} · <span dir="ltr">{r.duration_ms} {c.ms}</span>
              </span>
            </div>
            {r.status === "failed" && r.error_detail && (
              <div style={{ fontSize: 13, marginTop: 4 }} dir="auto">{c.reasonLabel}: {failureReasonLabel(lang, r.error_detail)}</div>
            )}
            {r.input_preview && <div style={{ color: "var(--text-secondary)", fontSize: 13, marginTop: 4 }} dir="auto">{c.inputPreview}: {r.input_preview}</div>}
            {r.status === "completed" && r.output_text && (
              <details style={{ marginTop: 4 }}>
                <summary>{c.resultTitle}</summary>
                <pre dir="auto" style={{ whiteSpace: "pre-wrap", margin: "6px 0 0" }}>{r.output_text}</pre>
              </details>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function SkillFoundryPanel({ soon = false }: { soon?: boolean } = {}) {
  const { lang } = useI18n();
  const c = SKILL_FOUNDRY_COPY[lang];
  const [templates, setTemplates] = useState<SkillTemplate[]>([]);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [runs, setRuns] = useState<SkillRun[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [result, setResult] = useState<{ status: string; output: string | null; error: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState(false);

  const loadHistory = useCallback(async () => {
    const h = await apiFetch<{ items: SkillRun[]; quota: Quota }>("/skill-runs?limit=20");
    setRuns(Array.isArray(h.items) ? h.items : []);
    setQuota(h.quota ?? null);
  }, []);

  useEffect(() => {
    let alive = true;
    apiFetch<{ items: SkillTemplate[]; quota: Quota }>("/skill-templates")
      .then((g) => {
        if (!alive) return;
        setTemplates(Array.isArray(g.items) ? g.items : []);
        setQuota(g.quota ?? null);
      })
      .catch(() => alive && setLoadError(true));
    loadHistory().catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [loadHistory]);

  const tpl = templates.find((x) => x.key === selected) || null;

  const run = async () => {
    if (!tpl || !text.trim()) return;
    setError(null);
    setResult(null);
    try {
      const r = await apiFetch<{ status: string; output: string | null; error: string | null; quota: Quota }>(`/skill-templates/${tpl.key}/run`, {
        method: "POST",
        body: JSON.stringify({ input: text }),
      });
      setResult({ status: r.status, output: r.output, error: r.error });
      setQuota(r.quota);
    } catch (err) {
      setError(err instanceof ApiClientError && err.code === "QUOTA_EXCEEDED" ? c.quotaReached : friendlyError(err));
    }
    await loadHistory().catch(() => undefined);
  };

  return (
    <div style={{ marginTop: 12 }}>
      <h4 style={{ margin: "8px 0 4px" }}>{c.galleryTitle} {soon && <SoonTag />}</h4>
      <p className="muted-text" style={{ margin: "0 0 4px" }}>{c.galleryNote}</p>
      <QuotaLine quota={quota} lang={lang} />
      {loadError && <StateBanner tone="error" message={c.loadFailed} />}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, margin: "8px 0" }}>
        {templates.map((x) => (
          <Button key={x.key} variant={x.key === selected ? "primary" : "secondary"} disabled={soon} aria-pressed={x.key === selected} title={lang === "ar" ? x.description_ar : x.description_en} onClick={() => { setSelected(x.key); setResult(null); setError(null); }}>
            {lang === "ar" ? x.name_ar : x.name_en}
          </Button>
        ))}
      </div>
      {tpl && (
        <div>
          <p className="muted-text" style={{ margin: "0 0 6px" }} dir="auto">{lang === "ar" ? tpl.description_ar : tpl.description_en}</p>
          <textarea
            className="input"
            rows={5}
            maxLength={tpl.max_input_chars}
            aria-label={c.inputLabel}
            placeholder={lang === "ar" ? tpl.input_hint_ar : tpl.input_hint_en}
            dir="auto"
            disabled={soon}
            style={{ width: "100%" }}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <div style={{ marginTop: 8 }}>
            <Button onClick={run} disabled={soon || !text.trim() || (quota !== null && quota.remaining <= 0)}>{c.run}</Button>
          </div>
        </div>
      )}
      {quota !== null && quota.remaining <= 0 && <StateBanner tone="info" message={c.quotaReached} />}
      {error && <StateBanner tone="error" message={error} />}
      {result && result.status === "completed" && result.output && (
        <div style={{ marginTop: 8 }}>
          <strong>{c.resultTitle}</strong>
          <pre dir="auto" style={{ whiteSpace: "pre-wrap", margin: "4px 0 0" }}>{result.output}</pre>
        </div>
      )}
      {result && result.status === "failed" && (
        <StateBanner tone="error" message={`${c.reasonLabel}: ${failureReasonLabel(lang, result.error)}`} />
      )}
      <h4 style={{ margin: "16px 0 4px" }}>{c.historyTitle}</h4>
      <Button variant="secondary" onClick={() => loadHistory().catch(() => undefined)}>{c.refresh}</Button>
      <RunHistoryList runs={runs} lang={lang} templates={templates} />
    </div>
  );
}

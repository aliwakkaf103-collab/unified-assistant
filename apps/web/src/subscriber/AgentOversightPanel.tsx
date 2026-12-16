import React, { useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import type { TranslationKey } from "../i18n/translations";

/** M7: read-only view of supervisor findings (open) and the latest evaluation per agent definition. */
export type Finding = { id: string; task_id: string; kind: string; detail: string; created_at: string };
export type Evaluation = { id: string; suite: string; score: number; passed: boolean; created_at: string };
export type DefEval = { id: string; name: string; latest: Evaluation | null };

const KIND_KEYS: Record<string, TranslationKey> = {
  timeout: "supKindTimeout",
  repeated_failure: "supKindRepeatedFailure",
  low_confidence: "supKindLowConfidence",
};

export function AgentOversightPanel({ initial }: { initial?: { findings: Finding[]; evals: DefEval[] } } = {}) {
  const { t, lang } = useI18n();
  const [findings, setFindings] = useState<Finding[] | null>(initial?.findings ?? null);
  const [evals, setEvals] = useState<DefEval[] | null>(initial?.evals ?? null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initial) return;
    let alive = true;
    (async () => {
      try {
        const f = await apiFetch<{ items: Finding[] }>("/agents/supervisor/findings");
        if (alive) setFindings(f.items || []);
        const defs = await apiFetch<{ items: { id: string; name: string }[] }>("/agents/definitions?limit=10");
        const rows: DefEval[] = [];
        for (const d of defs.items || []) {
          const e = await apiFetch<{ items: Evaluation[] }>(`/agents/definitions/${d.id}/evaluations`);
          rows.push({ id: d.id, name: d.name, latest: (e.items || [])[0] ?? null });
        }
        if (alive) setEvals(rows);
      } catch (err) {
        if (alive) setError(friendlyError(err));
      }
    })();
    return () => {
      alive = false;
    };
  }, [initial]);

  return (
    <section aria-label={t("supPanelTitle")} data-testid="agent-oversight" style={{ marginTop: 16 }}>
      <strong>{t("supPanelTitle")}</strong>
      {error && <p className="text-danger" role="alert">{error}</p>}
      <h4 style={{ margin: "8px 0 4px" }}>{t("supPanelFindings")}</h4>
      {findings && findings.length === 0 && <p className="muted-text">{t("supPanelNoFindings")}</p>}
      {findings && findings.length > 0 && (
        <ul>
          {findings.map((f) => (
            <li key={f.id}>
              <span>{t(KIND_KEYS[f.kind] ?? "supKindTimeout")}</span>
              {" · "}
              <span dir="ltr">{f.detail}</span>
              {" · "}
              <span>{formatDateTime(f.created_at, lang)}</span>
            </li>
          ))}
        </ul>
      )}
      <h4 style={{ margin: "8px 0 4px" }}>{t("supPanelEvals")}</h4>
      {evals && evals.every((e) => !e.latest) && <p className="muted-text">{t("supPanelNoEvals")}</p>}
      {evals && evals.some((e) => e.latest) && (
        <ul>
          {evals.filter((e) => e.latest).map((e) => (
            <li key={e.id}>
              <span>{e.name}</span>
              {" · "}
              <span dir="ltr">{e.latest!.suite} {Math.round(e.latest!.score * 100)}%</span>
              {" · "}
              <span>{t(e.latest!.passed ? "supEvalPassed" : "supEvalFailed")}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

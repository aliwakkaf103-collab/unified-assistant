import React, { useState } from "react";
import { apiFetch } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { Button } from "./ui";

export type OpportunityResult = {
  title: string;
  total: number;
  basis: { criteria_scored: number; criteria_expected: number; confidence: string; missing: string[]; note: string };
};

export const CRITERIA = ["demand", "feasibility", "differentiation", "risk", "cost", "effort"] as const;

/** Pure view of one advisory result. */
export function OpportunityResultView({ r }: { r: OpportunityResult }) {
  const { t } = useI18n();
  return (
    <div className="opportunity-result" role="status">
      <p style={{ margin: "0 0 4px" }}>
        {t("oppTotal")}: <strong><bdi dir="ltr">{r.total}</bdi></strong> / 100
      </p>
      <p className="muted-text" style={{ margin: 0 }}>
        {t("oppBasis")}: <bdi dir="ltr">{r.basis.criteria_scored}/{r.basis.criteria_expected}</bdi> · {t("oppConfidence")}: {r.basis.confidence}. {t("oppAdvisory")}
      </p>
    </div>
  );
}

/** M11: advisory opportunity scoring sheet. Estimates are the user's own; nothing is stored. */
export function OpportunityScoreCard() {
  const { t } = useI18n();
  const [title, setTitle] = useState("");
  const [scores, setScores] = useState<Record<string, string>>({});
  const [res, setRes] = useState<OpportunityResult | null>(null);
  const [err, setErr] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    const criteria = CRITERIA.filter((c) => scores[c] !== undefined && scores[c] !== "").map((c) => ({ name: c, score: Number(scores[c]) }));
    if (!title.trim() || !criteria.length) { setErr(t("oppNeedInput")); return; }
    try {
      setRes(await apiFetch<OpportunityResult>("/opportunities/score", { method: "POST", body: JSON.stringify({ title: title.trim(), criteria }) }));
    } catch {
      setErr(t("oppFailed"));
    }
  };
  return (
    <section className="opportunity-card" aria-label={t("oppTitle")} style={{ marginBottom: 14 }}>
      <h3 style={{ margin: "0 0 6px" }}>{t("oppTitle")}</h3>
      <form onSubmit={submit} className="form-grid">
        <label>
          <span>{t("oppName")}</span>
          <input className="input" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        {CRITERIA.map((c) => (
          <label key={c}>
            <span>{t(`oppC_${c}`)} (0-5)</span>
            <input className="input" dir="ltr" type="number" inputMode="decimal" min={0} max={5} step="0.5" value={scores[c] ?? ""} onChange={(e) => setScores({ ...scores, [c]: e.target.value })} />
          </label>
        ))}
        <div style={{ alignSelf: "flex-end" }}><Button type="submit">{t("oppScore")}</Button></div>
      </form>
      {err && <p role="alert" className="muted-text">{err}</p>}
      {res && <OpportunityResultView r={res} />}
    </section>
  );
}

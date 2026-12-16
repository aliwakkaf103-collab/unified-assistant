import { formatUsd } from "../formatUsd";
import React from "react";
import { useI18n } from "../i18n/I18nContext";

export type DailyPoint = { date: string; cost_usd: number };
export type MonthlyPoint = { month: string; cost_usd: number };

const money = (v: number) => formatUsd(v, v >= 1 ? 2 : 4);

function Bars({ points, title }: { points: { label: string; value: number }[]; title: string }) {
  const max = Math.max(0.000001, ...points.map((p) => p.value));
  const w = 300;
  const h = 90;
  const gap = 2;
  const bw = (w - gap * (points.length - 1)) / points.length;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={title} style={{ width: "100%", height: "auto", maxHeight: 140 }} preserveAspectRatio="none" focusable="false">
      {points.map((p, i) => {
        const bh = p.value <= 0 ? 1 : Math.max(2, (p.value / max) * (h - 4));
        return <rect key={p.label} x={i * (bw + gap)} y={h - bh} width={bw} height={bh} rx={1} fill="var(--accent-primary)" opacity={p.value <= 0 ? 0.25 : 1}><title>{`${p.label}: ${money(p.value)}`}</title></rect>;
      })}
    </svg>
  );
}

export function UsageChart({ daily, monthly }: { daily: DailyPoint[]; monthly: MonthlyPoint[] }) {
  const { t } = useI18n();
  const total = (rows: { cost_usd: number }[]) => rows.reduce((a, r) => a + r.cost_usd, 0);
  // A fresh account has no spend rows at all: one calm empty line beats two empty charts.
  if (!daily.length && !monthly.length) {
    return <p className="muted-text">{t("usageChartEmpty")}</p>;
  }
  return (
    <div className="usage-chart" style={{ display: "grid", gap: 16, marginBottom: 14 }}>
      <section aria-labelledby="usage-chart-daily">
        <h3 id="usage-chart-daily" style={{ fontSize: 14, margin: "0 0 6px" }}>{t("usageChartDaily")} <bdi dir="ltr" className="muted-text">{money(total(daily))}</bdi></h3>
        <Bars points={daily.map((d) => ({ label: d.date, value: d.cost_usd }))} title={t("usageChartDaily")} />
        <table className="sr-only">
          <caption>{t("usageChartDaily")}</caption>
          <thead><tr><th scope="col">{t("usageChartDate")}</th><th scope="col">{t("usageColCost")}</th></tr></thead>
          <tbody>{daily.map((d) => <tr key={d.date}><td>{d.date}</td><td>{money(d.cost_usd)}</td></tr>)}</tbody>
        </table>
      </section>
      <section aria-labelledby="usage-chart-monthly">
        <h3 id="usage-chart-monthly" style={{ fontSize: 14, margin: "0 0 6px" }}>{t("usageChartMonthly")} <bdi dir="ltr" className="muted-text">{money(total(monthly))}</bdi></h3>
        <Bars points={monthly.map((d) => ({ label: d.month, value: d.cost_usd }))} title={t("usageChartMonthly")} />
        <table className="sr-only">
          <caption>{t("usageChartMonthly")}</caption>
          <thead><tr><th scope="col">{t("usageChartDate")}</th><th scope="col">{t("usageColCost")}</th></tr></thead>
          <tbody>{monthly.map((d) => <tr key={d.month}><td>{d.month}</td><td>{money(d.cost_usd)}</td></tr>)}</tbody>
        </table>
      </section>
    </div>
  );
}

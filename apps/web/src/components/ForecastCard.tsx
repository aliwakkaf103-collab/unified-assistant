import { formatUsd } from "../formatUsd";
import React, { useEffect, useState } from "react";
import { apiFetch } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { StateBanner } from "./ui";

export type Forecast = {
  month: string;
  month_to_date_usd: number;
  avg_daily_usd: number;
  projected_month_end_usd: number;
  monthly_limit_usd: number;
  projected_pct_of_limit: number | null;
  would_exceed_limit: boolean;
  limit_reached_on: string | null;
  basis: { window_days: number; days_with_spend: number; remaining_days_in_month: number; confidence: "low" | "medium" };
};

export type OutlookItem = {
  key: string;
  month_to_date_usd: number;
  avg_daily_usd: number;
  projected_month_end_usd: number;
  days_with_spend: number;
  share_pct: number;
  groups?: number;
};
export type Outlook = { month: string; projected_total_usd: number; items: OutlookItem[]; basis: { window_days: number; groups: number } };

const usd = (n: number) => formatUsd(n);

/** M11 slice 2: where the projected spend comes from, per provider/model. */
export function OutlookView({ o }: { o: Outlook }) {
  const { t } = useI18n();
  if (!o.items.length) return null;
  return (
    <section className="outlook-card" aria-label={t("outlookTitle")} style={{ marginBottom: 14 }}>
      <h3 style={{ margin: "0 0 6px" }}>{t("outlookTitle")}</h3>
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th scope="col" style={{ textAlign: "start" }}>{t("outlookModel")}</th>
              <th scope="col" style={{ textAlign: "end" }}>{t("outlookMtd")}</th>
              <th scope="col" style={{ textAlign: "end" }}>{t("outlookProjected")}</th>
              <th scope="col" style={{ textAlign: "end" }}>{t("outlookShare")}</th>
            </tr>
          </thead>
          <tbody>
            {o.items.map((i) => (
              <tr key={i.key}>
                <th scope="row" style={{ textAlign: "start", fontWeight: "normal" }}>
                  <bdi dir="ltr">{i.key === "other" ? `${t("outlookOther")} (${i.groups ?? 0})` : i.key}</bdi>
                </th>
                <td style={{ textAlign: "end" }}><bdi dir="ltr">{usd(i.month_to_date_usd)}</bdi></td>
                <td style={{ textAlign: "end" }}><bdi dir="ltr">{usd(i.projected_month_end_usd)}</bdi></td>
                <td style={{ textAlign: "end" }}><bdi dir="ltr">{i.share_pct}%</bdi></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted-text" style={{ margin: "4px 0 0" }}>{t("forecastAdvisory")}</p>
    </section>
  );
}

/** Pure view, so tests can render it without the network. */
export function ForecastView({ f }: { f: Forecast }) {
  const { t } = useI18n();
  return (
    <section className="forecast-card" aria-label={t("forecastTitle")} style={{ marginBottom: 14 }}>
      <h3 style={{ margin: "0 0 6px" }}>{t("forecastTitle")}</h3>
      <p style={{ margin: "0 0 4px" }}>
        {t("forecastProjected")}: <strong><bdi dir="ltr">{usd(f.projected_month_end_usd)}</bdi></strong>{" "}
        {t("forecastOfLimit")} <bdi dir="ltr">{usd(f.monthly_limit_usd)}</bdi>
        {f.projected_pct_of_limit !== null && <> (<bdi dir="ltr">{f.projected_pct_of_limit}%</bdi>)</>}
      </p>
      {f.would_exceed_limit && (
        <StateBanner tone="error" message={`${t("forecastExceeds")}${f.limit_reached_on ? ` ${t("forecastAround")} ${f.limit_reached_on}` : ""}`} />
      )}
      <p className="muted-text" style={{ margin: "4px 0 0" }}>
        {t("forecastBasis")}: {f.basis.window_days} {t("forecastDays")}, {f.basis.days_with_spend} {t("forecastDaysWithSpend")},{" "}
        {f.basis.confidence === "low" ? t("forecastConfLow") : t("forecastConfMedium")}. {t("forecastAdvisory")}
      </p>
    </section>
  );
}

export function ForecastCard({ reloadKey = 0 }: { reloadKey?: number }) {
  const [f, setF] = useState<Forecast | null>(null);
  useEffect(() => {
    let live = true;
    apiFetch<Forecast>("/usage/forecast")
      .then((d) => { if (live && d && typeof d.projected_month_end_usd === "number" && d.basis) setF(d); })
      .catch(() => { if (live) setF(null); });
    return () => { live = false; };
  }, [reloadKey]);
  const [o, setO] = useState<Outlook | null>(null);
  useEffect(() => {
    let live = true;
    apiFetch<Outlook>("/usage/outlook")
      .then((d) => { if (live && d && Array.isArray(d.items)) setO(d); })
      .catch(() => { if (live) setO(null); });
    return () => { live = false; };
  }, [reloadKey]);
  return f ? <><ForecastView f={f} />{o ? <OutlookView o={o} /> : null}</> : null;
}

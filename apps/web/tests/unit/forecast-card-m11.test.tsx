import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";
import { ForecastView, type Forecast } from "../../src/components/ForecastCard";

const base: Forecast = {
  month: "2026-12", month_to_date_usd: 20, avg_daily_usd: 2, projected_month_end_usd: 62, monthly_limit_usd: 200,
  projected_pct_of_limit: 31, would_exceed_limit: false, limit_reached_on: null,
  basis: { window_days: 7, days_with_spend: 7, remaining_days_in_month: 21, confidence: "medium" },
};
const html = (f: Forecast) => renderToStaticMarkup(<I18nProvider><ForecastView f={f} /></I18nProvider>);

describe("M11 forecast card", () => {
  it("shows projection, limit, basis and advisory note in Arabic by default", () => {
    const h = html(base);
    expect(h).toContain(TRANSLATIONS.ar.forecastTitle);
    expect(h).toContain("$62.00");
    expect(h).toContain("$200.00");
    expect(h).toContain("31%");
    expect(h).toContain(TRANSLATIONS.ar.forecastAdvisory);
    expect(h).not.toContain('role="alert"');
  });
  it("exceeding limit shows an alert with the date; low confidence is labelled", () => {
    const h = html({ ...base, would_exceed_limit: true, limit_reached_on: "2026-12-20", basis: { ...base.basis, days_with_spend: 2, confidence: "low" } });
    expect(h).toContain('role="alert"');
    expect(h).toContain("2026-12-20");
    expect(h).toContain(TRANSLATIONS.ar.forecastConfLow);
  });
  it("null percent renders without a percent", () => {
    expect(html({ ...base, projected_pct_of_limit: null })).not.toContain("%");
  });
  it("every forecast key exists in both languages and EN has no Arabic", () => {
    const keys = Object.keys(TRANSLATIONS.ar).filter((k) => k.startsWith("forecast")) as (keyof typeof TRANSLATIONS.ar)[];
    expect(keys.length).toBe(11);
    for (const k of keys) {
      expect(TRANSLATIONS.en[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).not.toMatch(/[\u0600-\u06FF]/);
    }
  });
});

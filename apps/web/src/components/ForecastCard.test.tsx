import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { OutlookView, type Outlook } from "./ForecastCard";

const o: Outlook = {
  month: "2026-12",
  projected_total_usd: 12.5,
  basis: { window_days: 7, groups: 8 },
  items: [
    { key: "openai/gpt-x", month_to_date_usd: 3, avg_daily_usd: 0.4, projected_month_end_usd: 10, days_with_spend: 5, share_pct: 80 },
    { key: "other", month_to_date_usd: 1, avg_daily_usd: 0.1, projected_month_end_usd: 2.5, days_with_spend: 2, share_pct: 20, groups: 3 },
  ],
};

describe("OutlookView", () => {
  it("renders one row per group with money and share, keys kept LTR", () => {
    const html = renderToStaticMarkup(<I18nProvider><OutlookView o={o} /></I18nProvider>);
    expect(html).toContain("openai/gpt-x");
    expect(html).toContain("$10.00");
    expect(html).toContain("80%");
    expect(html).toContain("(3)");
    expect(html).toContain('dir="ltr"');
    expect(html).toContain('scope="row"');
  });
  it("renders nothing without data", () => {
    const html = renderToStaticMarkup(<I18nProvider><OutlookView o={{ ...o, items: [] }} /></I18nProvider>);
    expect(html).toBe("");
  });
});

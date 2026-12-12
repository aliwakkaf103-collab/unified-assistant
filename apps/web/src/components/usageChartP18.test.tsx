import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { UsageChart } from "./UsageChart";

describe("P18 UsageChart", () => {
  const daily = Array.from({ length: 30 }, (_, i) => ({ date: `2026-11-${String(i + 1).padStart(2, "0")}`, cost_usd: i === 3 ? 1.5 : 0 }));
  const monthly = Array.from({ length: 6 }, (_, i) => ({ month: `2026-0${i + 1}`, cost_usd: i }));
  const html = renderToStaticMarkup(<I18nProvider><UsageChart daily={daily} monthly={monthly} /></I18nProvider>);
  it("draws two svg charts with accessible names", () => {
    expect(html.match(/<svg[^>]*role="img"[^>]*aria-label=/g)?.length).toBe(2);
    expect(html.match(/<rect/g)?.length).toBe(36);
  });
  it("has a screen-reader table fallback with every row", () => {
    expect(html.match(/<table class="sr-only"/g)?.length).toBe(2);
    expect(html.match(/<tr>/g)?.length).toBe(38);
    expect(html).toContain("$1.50");
  });
  it("shows one empty line instead of empty charts when nothing was spent", () => {
    const empty = renderToStaticMarkup(<I18nProvider><UsageChart daily={[]} monthly={[]} /></I18nProvider>);
    expect(empty).toContain("لا يوجد إنفاق");
    expect(empty).not.toContain("<svg");
    expect(empty).not.toContain("<table");
  });
});

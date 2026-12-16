import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { OpportunityResultView, OpportunityScoreCard } from "./OpportunityScoreCard";

describe("OpportunityScoreCard", () => {
  it("renders total and basis, numbers kept LTR", () => {
    const html = renderToStaticMarkup(<I18nProvider><OpportunityResultView r={{ title: "x", total: 80, basis: { criteria_scored: 6, criteria_expected: 6, confidence: "low", missing: [], note: "" } }} /></I18nProvider>);
    expect(html).toContain("80");
    expect(html).toContain("6/6");
    expect(html).toContain('dir="ltr"');
  });
  it("renders one input per criterion", () => {
    const html = renderToStaticMarkup(<I18nProvider><OpportunityScoreCard /></I18nProvider>);
    expect((html.match(/type="number"/g) || []).length).toBe(6);
  });
});

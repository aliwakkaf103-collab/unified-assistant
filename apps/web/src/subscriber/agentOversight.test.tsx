import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { AgentOversightPanel } from "./AgentOversightPanel";

type Init = NonNullable<Parameters<typeof AgentOversightPanel>[0]>["initial"];
const render = (initial: Init) =>
  renderToStaticMarkup(<I18nProvider><AgentOversightPanel initial={initial} /></I18nProvider>);

describe("agent oversight panel", () => {
  it("lists open findings and the latest evaluation, read-only (no buttons or inputs)", () => {
    const html = render({
      findings: [{ id: "f1", task_id: "t1", kind: "repeated_failure", detail: "failed after 3 attempts", created_at: "2026-12-04T08:00:00Z" }],
      evals: [{ id: "d1", name: "Researcher", latest: { id: "e1", suite: "smoke", score: 0.9, passed: true, created_at: "2026-12-04T08:00:00Z" } }],
    });
    expect(html).toContain(TRANSLATIONS.ar.supKindRepeatedFailure);
    expect(html).toContain("failed after 3 attempts");
    expect(html).toContain("Researcher");
    expect(html).toContain("90%");
    expect(html).toContain(TRANSLATIONS.ar.supEvalPassed);
    expect(html).not.toMatch(/<button|<input/);
  });
  it("shows empty states", () => {
    const html = render({ findings: [], evals: [{ id: "d1", name: "X", latest: null }] });
    expect(html).toContain(TRANSLATIONS.ar.supPanelNoFindings);
    expect(html).toContain(TRANSLATIONS.ar.supPanelNoEvals);
  });
  it("has ar and en copy for every key", () => {
    for (const k of ["supPanelTitle", "supPanelFindings", "supPanelNoFindings", "supPanelEvals", "supPanelNoEvals", "supKindTimeout", "supKindRepeatedFailure", "supKindLowConfidence", "supEvalPassed", "supEvalFailed"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

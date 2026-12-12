import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { QuotaLine, RunHistoryList, SkillFoundryPanel, SkillRun, SkillTemplate } from "./SkillFoundryPanel";
import { failureReasonLabel, SKILL_FOUNDRY_COPY, statusLabel } from "./skillFoundryCopy";

const templates: SkillTemplate[] = [
  { key: "summarise", name_en: "Summarise", name_ar: "تلخيص", description_en: "d", description_ar: "و", input_hint_en: "h", input_hint_ar: "ه", max_input_chars: 6000 },
];
const run = (over: Partial<SkillRun>): SkillRun => ({
  id: "1", template_key: "summarise", skill_name: "builtin:summarise", status: "completed", error_detail: null,
  duration_ms: 12, created_at: "2026-12-03T10:00:00Z", input_preview: "hello", output_text: "short", ...over,
});

describe("skill foundry copy", () => {
  it("has the same keys in Arabic and English, none empty", () => {
    expect(Object.keys(SKILL_FOUNDRY_COPY.ar).sort()).toEqual(Object.keys(SKILL_FOUNDRY_COPY.en).sort());
    for (const lang of ["ar", "en"] as const) for (const v of Object.values(SKILL_FOUNDRY_COPY[lang])) expect(v.trim()).not.toBe("");
  });
  it("localizes every backend failure code and passes unknown text through", () => {
    for (const code of ["llm_unavailable", "llm_not_free", "empty_output"]) {
      expect(failureReasonLabel("en", code)).not.toBe(code);
      expect(failureReasonLabel("ar", code)).not.toBe(code);
      expect(failureReasonLabel("ar", code)).not.toBe(failureReasonLabel("en", code));
    }
    expect(failureReasonLabel("en", "Skill execution timed out")).toBe("Skill execution timed out");
    expect(failureReasonLabel("en", null)).toBe("");
    expect(statusLabel("en", "failed")).toBe("Failed");
    expect(statusLabel("en", "weird")).toBe("weird");
  });
});

describe("RunHistoryList", () => {
  it("shows the failure reason for a failed run and a result for a completed one", () => {
    const html = renderToStaticMarkup(
      <I18nProvider>
        <RunHistoryList lang="en" templates={templates} runs={[run({ id: "a", status: "failed", error_detail: "llm_unavailable", output_text: "" }), run({ id: "b" })]} />
      </I18nProvider>,
    );
    expect(html).toContain("Failure reason: The free model is unavailable right now");
    expect(html).toContain("Summarise");
    expect(html).toContain("short");
    expect(html).toContain("Failed");
  });
  it("renders Arabic names and the empty state", () => {
    const ar = renderToStaticMarkup(<I18nProvider><RunHistoryList lang="ar" templates={templates} runs={[run({})]} /></I18nProvider>);
    expect(ar).toContain("تلخيص");
    const empty = renderToStaticMarkup(<I18nProvider><RunHistoryList lang="en" templates={[]} runs={[]} /></I18nProvider>);
    expect(empty).toContain("No runs yet.");
  });
  it("escapes model output and input previews", () => {
    const html = renderToStaticMarkup(<I18nProvider><RunHistoryList lang="en" templates={templates} runs={[run({ output_text: "<img src=x onerror=alert(1)>", input_preview: "<script>x</script>" })]} /></I18nProvider>);
    expect(html).not.toContain("<img");
    expect(html).not.toContain("<script>");
  });
});

describe("QuotaLine and panel shell", () => {
  it("shows used/limit and hides when unknown", () => {
    expect(renderToStaticMarkup(<QuotaLine lang="en" quota={{ limit: 30, used: 4, remaining: 26, resets_at: "x" }} />)).toContain("4/30");
    expect(renderToStaticMarkup(<QuotaLine lang="en" quota={null} />)).toBe("");
  });
  it("renders the gallery shell before data loads", () => {
    const html = renderToStaticMarkup(<I18nProvider><SkillFoundryPanel /></I18nProvider>);
    expect(html).toContain("سجل التشغيل"); // default language is Arabic
  });
});

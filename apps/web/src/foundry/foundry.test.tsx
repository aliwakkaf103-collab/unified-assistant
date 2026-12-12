import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { SkillFoundryPanel } from "./SkillFoundryPanel";
import { errorText, parseManifest, sha256Hex, stepStatusKey } from "./foundryUtils";

const KNOWN = ["NOT_OBJECT", "MISSING_KEYS", "PERMISSIONS_TYPE", "FORBIDDEN_PERMISSIONS", "TOOLS_TYPE", "UNKNOWN_TOOLS", "BAD_TIMEOUT", "EXEC_POLICY_TYPE", "HOST_FS", "DOCKER_SOCKET", "BAD_EGRESS", "BAD_STEPS", "BUDGET_TYPE", "BAD_COST", "BAD_JSON"];

describe("foundry i18n", () => {
  it("has identical sf* keys in AR and EN, none empty", () => {
    const ar = Object.keys(TRANSLATIONS.ar).filter((k) => k.startsWith("sf")).sort();
    const en = Object.keys(TRANSLATIONS.en).filter((k) => k.startsWith("sf")).sort();
    expect(ar).toEqual(en);
    expect(ar.length).toBeGreaterThan(40);
    for (const k of ar) {
      expect((TRANSLATIONS.ar as Record<string, string>)[k].trim()).not.toBe("");
      expect((TRANSLATIONS.en as Record<string, string>)[k].trim()).not.toBe("");
    }
  });
  it("every server error code renders localized text in both languages, with items filled", () => {
    for (const lang of ["ar", "en"] as const) {
      const t = (k: keyof typeof TRANSLATIONS.ar) => TRANSLATIONS[lang][k] as string;
      for (const code of KNOWN) {
        const txt = errorText(t, { code, field: "f", message: "raw english", items: ["root", "x"] });
        expect(txt).not.toContain("raw english");
        expect(txt).not.toContain("{items}");
        expect(txt.length).toBeGreaterThan(5);
      }
      expect(errorText(t, { code: "MISSING_KEYS", field: "", message: "", items: ["outputs"] })).toContain("outputs");
      expect(errorText(t, { code: "NEW_CODE", field: "timeout", message: "", items: [] })).toContain("timeout");
    }
  });
  it("arabic placeholders are preserved", () => {
    for (const k of ["sfPublished", "sfRolledBack", "sfRestoreConfirm", "sfEgressDenied"] as const) {
      const placeholders = (s: string) => (s.match(/\{\w+\}/g) || []).sort().join();
      expect(placeholders(TRANSLATIONS.ar[k])).toBe(placeholders(TRANSLATIONS.en[k]));
    }
  });
});

describe("foundry utils", () => {
  it("parses only JSON objects", () => {
    expect(parseManifest('{"a":1}')).toEqual({ a: 1 });
    expect(parseManifest("[1]")).toBeNull();
    expect(parseManifest("{bad")).toBeNull();
    expect(parseManifest("null")).toBeNull();
  });
  it("hashes to 64 hex chars", async () => {
    expect(await sha256Hex("abc")).toMatch(/^[0-9a-f]{64}$/);
  });
  it("unknown step status falls back safely", () => {
    expect(stepStatusKey("weird")).toBe("sfStepUnknown");
    expect(stepStatusKey("side_effect_blocked")).toBe("sfStepSideEffect");
  });
});

describe("SkillFoundryPanel", () => {
  it("renders step 1 with no manifest, history or dry-run controls before a draft exists", () => {
    const html = renderToStaticMarkup(<I18nProvider><SkillFoundryPanel skills={[]} onReload={async () => {}} /></I18nProvider>);
    expect(html).toContain(TRANSLATIONS.ar.sfTitle);
    expect(html).toContain("knowledge_search");
    expect(html).not.toContain(TRANSLATIONS.ar.sfDryRun);
    expect(html).not.toContain(TRANSLATIONS.ar.sfHistory);
  });
  it("lists existing skills to open", () => {
    const html = renderToStaticMarkup(<I18nProvider><SkillFoundryPanel skills={[{ id: "1", name: "alpha-skill" }]} onReload={async () => {}} /></I18nProvider>);
    expect(html).toContain("alpha-skill");
  });
});

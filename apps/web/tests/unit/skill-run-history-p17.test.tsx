import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { SkillRunHistory } from "../../src/screens/SkillRunHistory";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("P17 SkillRunHistory", () => {
  it("renders collapsed with an expand button (no fetch in static render)", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><SkillRunHistory skillId="abc" /></I18nProvider>,
    );
    expect(html).toContain('aria-expanded="false"');
    expect(html).not.toContain("skill-history-panel");
  });
  it("strings exist in Arabic and English", () => {
    for (const k of ["skillRunHistory", "skillRunsEmpty"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

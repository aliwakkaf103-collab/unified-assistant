import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { QuietHoursPanel } from "./QuietHoursPanel";
import { quietWindowValid } from "./quietHours";

describe("quiet hours web", () => {
  it("renders the stored window with a labelled switch and two time inputs", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><QuietHoursPanel initial={{ enabled: true, start: "23:15", end: "06:45", tz: "Asia/Damascus" }} /></I18nProvider>,
    );
    expect(html).toContain('type="checkbox"');
    expect(html.match(/type="time"/g)?.length).toBe(2);
    expect(html).toContain('value="23:15"');
    expect(html).toContain('value="06:45"');
    expect(html).toContain("Asia/Damascus");
    expect(html).toContain(TRANSLATIONS.ar.quietHoursTitle);
  });
  it("has Arabic and English copy for every key", () => {
    for (const k of ["quietHoursTitle", "quietHoursHint", "quietHoursEnable", "quietHoursFrom", "quietHoursTo", "quietHoursSaved"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
  it("validates the window before saving", () => {
    expect(quietWindowValid("22:00", "07:00")).toBe(true);
    expect(quietWindowValid("22:00", "22:00")).toBe(false);
    expect(quietWindowValid("", "07:00")).toBe(false);
    expect(quietWindowValid("24:00", "07:00")).toBe(false);
  });
});

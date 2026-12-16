import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { HEARTBEAT_STALE_SECONDS, WorkerAlarm } from "../../src/admin/HealthPanel";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("S30 WorkerAlarm", () => {
  it("renders an error banner when the heartbeat is stale", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><WorkerAlarm ageSeconds={HEARTBEAT_STALE_SECONDS + 60} /></I18nProvider>,
    );
    expect(html.length).toBeGreaterThan(20);
    expect(html).toContain('role="alert"');
  });
  it("renders nothing when the heartbeat is fresh or unknown", () => {
    expect(renderToStaticMarkup(<I18nProvider><WorkerAlarm ageSeconds={5} /></I18nProvider>)).toBe("");
    expect(renderToStaticMarkup(<I18nProvider><WorkerAlarm ageSeconds={null} /></I18nProvider>)).toBe("");
  });
  it("alarm copy exists in Arabic and English", () => {
    expect(TRANSLATIONS.ar.healthWorkerAlarm).toBeTruthy();
    expect(TRANSLATIONS.en.healthWorkerAlarm).toBeTruthy();
  });
});

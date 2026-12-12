import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { HealthPanel, HEARTBEAT_STALE_SECONDS, workerState } from "../../src/admin/HealthPanel";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("P27 workerState thresholds", () => {
  it("treats a fresh heartbeat as ok", () => {
    expect(workerState(0)).toBe("ok");
    expect(workerState(HEARTBEAT_STALE_SECONDS)).toBe("ok");
  });
  it("treats an old heartbeat as stale", () => {
    expect(workerState(HEARTBEAT_STALE_SECONDS + 1)).toBe("stale");
    expect(workerState(3600)).toBe("stale");
  });
  it("treats a missing heartbeat as unknown", () => {
    expect(workerState(null)).toBe("unknown");
    expect(workerState(undefined)).toBe("unknown");
  });
});

describe("P27 HealthPanel", () => {
  it("renders the loading state inside a titled card (effects do not fire in static render)", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><HealthPanel /></I18nProvider>,
    );
    expect(html).toContain('role="status"');
    expect(html.length).toBeGreaterThan(20);
  });
  it("every health-panel string exists in Arabic and English, none empty", () => {
    for (const k of [
      "healthLoadFailed", "healthWorker", "healthWorkerOk", "healthWorkerStale", "healthWorkerUnknown",
      "healthLlmKey", "healthYes", "healthNo", "healthRefresh", "healthLastCompleted",
      "healthByStatus", "healthUpdatedAt", "loadingData", "retry",
    ] as const) {
      expect(TRANSLATIONS.ar[k], `ar.${k}`).toBeTruthy();
      expect(TRANSLATIONS.en[k], `en.${k}`).toBeTruthy();
    }
  });
});

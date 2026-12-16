import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { OfflineQueue, queueIndicatorKey } from "../../src/components/OfflineQueue";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";

const render = (online: boolean, waiting: number) => renderToStaticMarkup(<I18nProvider><OfflineQueue online={online} waiting={waiting} /></I18nProvider>);

describe("W17 offline queue indicator", () => {
  it("picks the message from connectivity and waiting count", () => {
    expect(queueIndicatorKey(true, 0)).toBeNull();
    expect(queueIndicatorKey(false, 0)).toBe("queueOffline");
    expect(queueIndicatorKey(false, 2)).toBe("queueOfflineWaiting");
    expect(queueIndicatorKey(true, 1)).toBe("queueBackOnline");
  });
  it("renders nothing while online with nothing waiting", () => {
    expect(render(true, 0)).toBe("");
  });
  it("renders a polite status with the count, Western digits", () => {
    const html = render(false, 3);
    expect(html).toContain('role="status"');
    expect(html).toContain(TRANSLATIONS.ar.queueOfflineWaiting.replace("{n}", "3"));
  });
  it("has AR and EN text for every key", () => {
    for (const k of ["queueOffline", "queueOfflineWaiting", "queueBackOnline"] as const) {
      expect(TRANSLATIONS.ar[k].length).toBeGreaterThan(3);
      expect(TRANSLATIONS.en[k].length).toBeGreaterThan(3);
    }
  });
});

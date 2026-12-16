// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { OfflineQueue } from "./OfflineQueue";

const html = (online: boolean, waiting: number) =>
  renderToStaticMarkup(<I18nProvider><OfflineQueue online={online} waiting={waiting} /></I18nProvider>);

describe("OfflineQueue", () => {
  it("renders nothing when online with nothing waiting", () => {
    expect(html(true, 0)).toBe("");
  });
  it("announces the offline state politely with role=status", () => {
    const out = html(false, 0);
    expect(out).toContain('role="status"');
    expect(out).toContain('aria-live="polite"');
    expect(out).toContain(TRANSLATIONS.ar.queueOffline);
  });
  it("fills the waiting count into the offline-waiting copy with Western digits", () => {
    const out = html(false, 3);
    expect(out).toContain("3");
    expect(out).not.toContain("{n}");
    expect(out).not.toMatch(/[٠-٩]/);
  });
  it("switches to the back-online copy once the connection returns", () => {
    expect(html(true, 2)).toContain(TRANSLATIONS.ar.queueBackOnline);
  });
});

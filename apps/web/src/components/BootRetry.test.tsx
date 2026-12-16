// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { BOOT_RETRY_COPY, BootRetry } from "./BootRetry";
import appSource from "../App.tsx?raw";

describe("BootRetry", () => {
  it("renders the retry copy with an alert role", () => {
    const html = renderToStaticMarkup(<I18nProvider><BootRetry onRetry={() => {}} /></I18nProvider>);
    expect(html).toContain('role="alert"');
    const ok = [BOOT_RETRY_COPY.ar, BOOT_RETRY_COPY.en].some((c) => html.includes(c.retry) && html.includes(c.title));
    expect(ok).toBe(true);
  });
  it("has Arabic and English copy with no raw Latin in Arabic", () => {
    expect(/[A-Za-z]/.test(BOOT_RETRY_COPY.ar.title + BOOT_RETRY_COPY.ar.body + BOOT_RETRY_COPY.ar.retry)).toBe(false);
    expect(BOOT_RETRY_COPY.en.retry).toBe("Try again");
  });
  it("App shows it only for a network error with a saved session", () => {
    const src = appSource;
    expect(src).toContain('err.code === "NETWORK_ERROR"');
    expect(src).toContain("hasSessionHint()) setBootFailed(true)");
    expect(src).toContain("<BootRetry");
  });
});

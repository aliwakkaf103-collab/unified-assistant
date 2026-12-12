// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { PrintButton } from "./PrintButton";

const realUA = navigator.userAgent;

function setUA(ua: string) {
  Object.defineProperty(navigator, "userAgent", { value: ua, configurable: true });
}

afterEach(() => setUA(realUA));

const html = () => renderToStaticMarkup(<I18nProvider><PrintButton /></I18nProvider>);

describe("PrintButton", () => {
  it("is active in a regular browser (window.print works there)", () => {
    setUA("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36");
    const out = html();
    expect(out).not.toContain("disabled");
    expect(out).not.toContain("soon-badge");
  });
  it("stays a disabled Soon marker inside the Android WebView (print is a no-op there)", () => {
    setUA("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/83.0 A30AndroidApp/1.0");
    const out = html();
    expect(out).toContain("disabled");
    expect(out).toContain("soon-badge");
  });
});

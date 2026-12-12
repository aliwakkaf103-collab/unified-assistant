// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { AuthScreen } from "./AuthScreen";
import appSource from "../App.tsx?raw";

const SESSION_EXPIRED_COPY = { ar: TRANSLATIONS.ar.sessionExpiredBanner, en: TRANSLATIONS.en.sessionExpiredBanner };

const render = (expired: boolean) => renderToStaticMarkup(<I18nProvider><AuthScreen onAuthenticated={() => {}} sessionExpired={expired} /></I18nProvider>);

describe("session-expired notice on the login screen", () => {
  it("shows the notice in the active language when the session expired", () => {
    const html = render(true);
    expect(html.includes(SESSION_EXPIRED_COPY.ar) || html.includes(SESSION_EXPIRED_COPY.en)).toBe(true);
    expect(html).toContain("auth-session-expired");
  });
  it("shows nothing on a normal visit", () => {
    expect(render(false)).not.toContain("auth-session-expired");
  });
  it("has Arabic copy without Latin letters and App wires and resets the flag", () => {
    expect(/[A-Za-z]/.test(SESSION_EXPIRED_COPY.ar)).toBe(false);
    expect(appSource).toContain("setSessionExpired(true)");
    expect(appSource).toContain("setSessionExpired(false)");
  });
});

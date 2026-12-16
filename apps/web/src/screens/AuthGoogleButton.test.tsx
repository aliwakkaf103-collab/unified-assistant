// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { AuthScreen, isAndroidAppWebView } from "./AuthScreen";

const render = () => renderToStaticMarkup(<I18nProvider><AuthScreen onAuthenticated={() => {}} /></I18nProvider>);

const realUA = navigator.userAgent;

function setUA(value: string) {
  Object.defineProperty(navigator, "userAgent", { value, configurable: true });
}

afterEach(() => setUA(realUA));

describe("Google sign-in button vs the Android wrapper WebView", () => {
  it("isAndroidAppWebView matches only the wrapper's UA marker", () => {
    setUA("Mozilla/5.0 (Linux; Android 11) Chrome/120.0 Mobile Safari/537.36 A30AndroidApp/2.1.0");
    expect(isAndroidAppWebView()).toBe(true);
    setUA("Mozilla/5.0 (Linux; Android 11) Chrome/120.0 Mobile Safari/537.36");
    expect(isAndroidAppWebView()).toBe(false);
  });

  it("shows the Google button in a normal browser", () => {
    setUA("Mozilla/5.0 (X11; Linux x86_64) Chrome/120.0 Safari/537.36");
    expect(render()).toContain('data-testid="google-signin"');
  });

  it("hides the Google button inside the Android wrapper so users are not sent to a dead end", () => {
    setUA("Mozilla/5.0 (Linux; Android 11; SM-A305F) Chrome/83.0 Mobile Safari/537.36 A30AndroidApp/2.1.0");
    expect(render()).not.toContain('data-testid="google-signin"');
  });
});

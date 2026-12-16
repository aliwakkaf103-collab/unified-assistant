// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { AuthScreen } from "./AuthScreen";

describe("login screen heading", () => {
  it("has exactly one h1 with the login title", () => {
    const html = renderToStaticMarkup(<I18nProvider><AuthScreen onAuthenticated={() => undefined} /></I18nProvider>);
    expect(html.match(/<h1/g)?.length).toBe(1);
    expect(html).toContain(`>${TRANSLATIONS.ar.authLoginTitle}</h1>`);
  });
});

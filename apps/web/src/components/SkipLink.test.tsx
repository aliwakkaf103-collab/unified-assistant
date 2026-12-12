// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS as translations } from "../i18n/translations";
import { AuthScreen } from "../screens/AuthScreen";
import { SkipLink } from "./SkipLink";

const render = (node: React.ReactElement) => renderToStaticMarkup(<I18nProvider>{node}</I18nProvider>);

describe("skip-to-content link", () => {
  it("renders an anchor to #main-content", () => {
    const html = render(<SkipLink />);
    expect(html).toContain('class="skip-link"');
    expect(html).toContain('href="#main-content"');
  });
  it("has AR and EN labels", () => {
    const t = translations as unknown as Record<string, Record<string, string>>;
    expect(t.ar.skipToContent).toBeTruthy();
    expect(t.en.skipToContent).toBeTruthy();
  });
  it("is on the signed-out screen with a focusable main target", () => {
    const html = render(<AuthScreen onAuthenticated={() => undefined} />);
    expect(html).toContain('href="#main-content"');
    expect(html).toMatch(/<main[^>]*id="main-content"[^>]*tabindex="-1"/);
  });
});

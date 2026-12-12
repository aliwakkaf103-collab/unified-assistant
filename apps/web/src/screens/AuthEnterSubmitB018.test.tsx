// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { AuthScreen } from "./AuthScreen";

// B018: Enter in a login field must submit. That works natively only because the email
// and password inputs and the submit button all live inside the single <form onSubmit>;
// jsdom does not implement implicit Enter submission, so the structure is what we pin.
describe("B018: login fields submit with Enter", () => {
  const html = renderToStaticMarkup(<I18nProvider><AuthScreen onAuthenticated={() => undefined} /></I18nProvider>);

  it("email and password inputs and a submit button share one form", () => {
    const form = /<form[^>]*>([\s\S]*?)<\/form>/.exec(html);
    expect(form, "login screen renders a form").not.toBeNull();
    const body = form![1];
    expect(body).toContain('type="email"');
    expect(body).toContain('type="password"');
    expect(body).toContain('type="submit"');
    // exactly one form on the screen: Enter can never target the wrong action
    expect(html.match(/<form/g)?.length).toBe(1);
  });
});

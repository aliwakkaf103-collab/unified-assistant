// @vitest-environment jsdom
import React from "react";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";
import { StateBanner } from "../../src/components/ui";
import { AuthScreen } from "../../src/screens/AuthScreen";

const SESSION_EXPIRED_COPY = { ar: TRANSLATIONS.ar.sessionExpiredBanner, en: TRANSLATIONS.en.sessionExpiredBanner };

const source = readFileSync("src/screens/AuthScreen.tsx", "utf8");

describe("auth form accessibility (W06)", () => {
  it("every label in the source has a matching input id", () => {
    const fors = [...source.matchAll(/htmlFor="([^"]+)"/g)].map((m) => m[1]);
    expect(fors.length).toBe(10);
    expect(new Set(fors).size).toBe(10);
    for (const id of fors) expect(source).toContain(`id="${id}"`);
    expect(source.match(/<label>/g)).toBeNull();
  });
  it("points every input at the error message through aria-describedby", () => {
    const inputs = source.match(/<input /g)?.length ?? 0;
    const described = source.match(/aria-describedby=\{error \? "auth-error" : undefined\}/g)?.length ?? 0;
    expect(inputs).toBe(10);
    // The slug input also points at its hint (auth-slug-hint) next to the error.
    const slugVariant = source.match(/aria-describedby=\{error \? "auth-error auth-slug-hint" : "auth-slug-hint"\}/g)?.length ?? 0;
    expect(described + slugVariant).toBe(inputs);
    expect(source).toContain('<StateBanner tone="error" message={error} id="auth-error" />');
  });
  it("StateBanner exposes the id on its alert element", () => {
    const html = renderToStaticMarkup(<I18nProvider><StateBanner tone="error" message="x" id="auth-error" /></I18nProvider>);
    expect(html).toMatch(/<div id="auth-error" role="alert"/);
  });
});

// Live Arabic UX audit (2026-12-04): the auth forms relied on native HTML5
// validation bubbles, which follow the browser UI locale, not the app locale, so
// the fully Arabic login page showed English "Please fill out this field.".
// AuthScreen now sets app-locale custom validity messages via onInvalid and
// clears them on input. Also pinned: the session-expired banner dismisses on
// mode switch, and EN auth error strings carry no Arabic.
function renderAuth(sessionExpired = false, path = "/") {
  window.history.pushState({}, "", path);
  return render(
    <I18nProvider>
      <AuthScreen onAuthenticated={() => undefined} sessionExpired={sessionExpired} />
    </I18nProvider>,
  );
}

describe("auth form localized validation (2026-12-04 audit)", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.history.pushState({}, "", "/");
  });
  afterEach(() => cleanup());

  it("Arabic UI: empty submit sets an Arabic custom validity message, cleared on input", () => {
    window.localStorage.setItem("ai_pref_lang", "ar");
    const { container } = renderAuth();
    const email = container.querySelector<HTMLInputElement>("#auth-email")!;
    fireEvent.invalid(email);
    expect(email.validity.customError).toBe(true);
    expect(email.validationMessage).toBe(TRANSLATIONS.ar.fieldRequired);
    expect(email.validationMessage).not.toMatch(/[A-Za-z]/);
    fireEvent.input(email, { target: { value: "ali@example.com" } });
    expect(email.validity.customError).toBe(false);
    expect(email.validationMessage).toBe("");
  });

  it("English UI: empty submit sets an English custom validity message", () => {
    window.localStorage.setItem("ai_pref_lang", "en");
    const { container } = renderAuth();
    const email = container.querySelector<HTMLInputElement>("#auth-email")!;
    fireEvent.invalid(email);
    expect(email.validationMessage).toBe(TRANSLATIONS.en.fieldRequired);
  });

  // jsdom does not implement validity.tooShort (always false), so the mapping is
  // pinned at source level here; valueMissing/typeMismatch/patternMismatch are
  // behaviour-tested above and below.
  it("every validity branch maps to a localized message", () => {
    expect(source).toContain('if (v.valueMissing) return t("fieldRequired");');
    expect(source).toContain('if (v.typeMismatch) return t("fieldEmailInvalid");');
    expect(source).toContain('if (v.tooShort) return t("fieldTooShort");');
    expect(source).toContain('if (v.patternMismatch) return t("fieldPatternInvalid");');
    expect(source.match(/onInvalid=\{handleInvalid\}/g)?.length).toBe(10);
    expect(source.match(/onInput=\{clearCustomValidity\}/g)?.length).toBe(10);
  });

  it("register mode: bad email and bad code map to localized type/pattern messages", () => {
    window.localStorage.setItem("ai_pref_lang", "ar");
    const { container } = renderAuth(false, "/register");
    const email = container.querySelector<HTMLInputElement>("#auth-email")!;
    fireEvent.input(email, { target: { value: "notanemail" } });
    fireEvent.invalid(email);
    expect(email.validity.typeMismatch).toBe(true);
    expect(email.validationMessage).toBe(TRANSLATIONS.ar.fieldEmailInvalid);
    const code = container.querySelector<HTMLInputElement>("#auth-email-code")!;
    fireEvent.input(code, { target: { value: "12" } });
    fireEvent.invalid(code);
    expect(code.validity.patternMismatch).toBe(true);
    expect(code.validationMessage).toBe(TRANSLATIONS.ar.fieldPatternInvalid);
  });

  it("session-expired banner is dismissed when switching auth mode", () => {
    window.localStorage.setItem("ai_pref_lang", "ar");
    renderAuth(true);
    expect(screen.getByText(SESSION_EXPIRED_COPY.ar)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: TRANSLATIONS.ar.authRegisterTitle }));
    expect(screen.queryByText(SESSION_EXPIRED_COPY.ar)).toBeNull();
  });

  it("EN auth error strings are English (no Arabic leak in the English block)", () => {
    for (const key of ["authAccountLocked", "authRegistrationClosed", "authGoogleFailed", "authResetTokenInvalid"] as const) {
      expect(TRANSLATIONS.en[key]).not.toMatch(/[؀-ۿ]/);
    }
  });
});

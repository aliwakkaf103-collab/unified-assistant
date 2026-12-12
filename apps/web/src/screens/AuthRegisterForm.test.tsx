// @vitest-environment jsdom
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { AuthScreen } from "./AuthScreen";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

async function renderRegister() {
  const el = document.createElement("div");
  document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<I18nProvider><AuthScreen onAuthenticated={() => undefined} /></I18nProvider>); });
  const toggle = Array.from(el.querySelectorAll("button")).find((b) => /إنشاء حساب/.test(b.textContent || ""));
  expect(toggle).toBeTruthy();
  await act(async () => { toggle!.click(); });
  return el;
}

describe("register form", () => {
  it("email field comes before the send-code button, code field after it", async () => {
    const el = await renderRegister();
    const order = Array.from(el.querySelectorAll("input,button")).map((n) => n.id || n.textContent || "");
    const iEmail = order.indexOf("auth-email");
    const iSend = order.findIndex((x) => x === TRANSLATIONS.ar.authSendEmailCode);
    const iCode = order.indexOf("auth-email-code");
    expect(iEmail).toBeGreaterThan(-1);
    expect(iSend).toBeGreaterThan(iEmail);
    expect(iCode).toBeGreaterThan(iSend);
    expect(el.querySelectorAll("#auth-email").length).toBe(1);
  });
  it("slug has a hint wired with aria-describedby, AR and EN present", async () => {
    const el = await renderRegister();
    const slug = el.querySelector("#auth-slug")!;
    expect(slug.getAttribute("aria-describedby")).toContain("auth-slug-hint");
    expect(el.querySelector("#auth-slug-hint")?.textContent).toBe(TRANSLATIONS.ar.authSlugHint);
    expect(TRANSLATIONS.en.authSlugHint).toMatch(/hyphen/);
    expect(TRANSLATIONS.ar.authSlugHint).toMatch(/[\u0600-\u06FF]/);
  });
  it("login mode still shows the email field once", async () => {
    const el = document.createElement("div");
    document.body.appendChild(el);
    await act(async () => { createRoot(el).render(<I18nProvider><AuthScreen onAuthenticated={() => undefined} /></I18nProvider>); });
    expect(el.querySelectorAll("#auth-email").length).toBe(1);
  });
});

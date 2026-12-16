// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { routeForPath } from "../../src/wave8/routes";
import { AppErrorBoundary, ErrorFallback, NotFoundScreen } from "../../src/wave8/ErrorScreens";
import { statusFromPayload } from "../../src/wave8/StatusPage";
import { TRANSLATIONS } from "../../src/i18n/translations";

afterEach(() => cleanup());

describe("W32/P32 path routing", () => {
  it("keeps the app paths, serves /status, 404s the rest", () => {
    for (const p of ["/", "", "/index.html", "/register", "/signup", "/register/"]) expect(routeForPath(p), p).toBe("app");
    for (const p of ["/status", "/status/"]) expect(routeForPath(p), p).toBe("status");
    for (const p of ["/nope", "/tasks", "/status/x", "/api/v1/me", "/index.htm"]) expect(routeForPath(p), p).toBe("notfound");
  });
});

describe("W32 localised 404 and error screens", () => {
  it("404 renders Arabic and English, rtl/ltr, with a way home", () => {
    const ar = renderToStaticMarkup(<NotFoundScreen lang="ar" />);
    expect(ar).toContain(TRANSLATIONS.ar.w8NotFoundTitle);
    expect(ar).toContain('dir="rtl"');
    expect(ar).toContain('href="/"');
    const en = renderToStaticMarkup(<NotFoundScreen lang="en" />);
    expect(en).toContain(TRANSLATIONS.en.w8NotFoundBody);
    expect(en).toContain('dir="ltr"');
  });
  it("error fallback offers reload and home in both languages", () => {
    for (const lang of ["ar", "en"] as const) {
      const html = renderToStaticMarkup(<ErrorFallback lang={lang} />);
      expect(html).toContain(TRANSLATIONS[lang].w8ErrorTitle);
      expect(html).toContain(TRANSLATIONS[lang].w8Reload);
    }
  });
  it("the boundary catches a render crash and shows the fallback in the saved language", () => {
    window.localStorage.setItem("ai_pref_lang", "en");
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const Boom = () => { throw new Error("secret user data"); };
    render(<AppErrorBoundary><Boom /></AppErrorBoundary>);
    expect(screen.getByTestId("error-boundary")).toBeTruthy();
    expect(screen.getByText(TRANSLATIONS.en.w8ErrorTitle)).toBeTruthy();
    const logged = spy.mock.calls.map((c) => c.join(" ")).join("\n");
    expect(logged).toContain("A30 render error: Error");
    spy.mockRestore();
    window.localStorage.removeItem("ai_pref_lang");
  });
  it("passes healthy children through", () => {
    render(<AppErrorBoundary><p>fine</p></AppErrorBoundary>);
    expect(screen.getByText("fine")).toBeTruthy();
  });
});

describe("P32 status payload", () => {
  it("maps the public status to open, frozen or down", () => {
    expect(statusFromPayload({ data: { frozen: false } }).kind).toBe("open");
    expect(statusFromPayload({ data: { frozen: true } }).kind).toBe("frozen");
    for (const bad of [null, {}, { data: {} }, { data: { frozen: "no" } }, "x"]) expect(statusFromPayload(bad).kind).toBe("down");
  });
});

describe("Wave 8 translations", () => {
  it("every w8 key exists in Arabic and English and is non-empty", () => {
    const ar = Object.keys(TRANSLATIONS.ar).filter((k) => k.startsWith("w8"));
    const en = Object.keys(TRANSLATIONS.en).filter((k) => k.startsWith("w8"));
    expect(ar.length).toBeGreaterThan(50);
    expect(ar.sort()).toEqual(en.sort());
    for (const k of ar) {
      expect((TRANSLATIONS.ar as Record<string, string>)[k], `ar.${k}`).toBeTruthy();
      expect((TRANSLATIONS.en as Record<string, string>)[k], `en.${k}`).toBeTruthy();
    }
  });
});

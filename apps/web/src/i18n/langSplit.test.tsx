// @vitest-environment jsdom
import React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getDictionary, loadDictionary, registerDictionary } from "./dictionaries";
import { I18nProvider, useI18n } from "./I18nContext";
import { TRANSLATIONS } from "./translations";
import { ERROR_SCREEN_COPY } from "../wave8/errorScreenCopy";
import appSource from "../App.tsx?raw";

function Probe() {
  const { t, lang, dir, setLang } = useI18n();
  return (
    <div>
      <span data-testid="label">{t("languageLabel")}</span>
      <span data-testid="lang">{lang}</span>
      <span data-testid="dir">{dir}</span>
      <button data-testid="to-en" onClick={() => setLang("en")} />
      <button data-testid="to-ar" onClick={() => setLang("ar")} />
    </div>
  );
}

const q = (root: HTMLElement, id: string) => root.querySelector(`[data-testid="${id}"]`) as HTMLElement;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

describe("per-language dictionaries", () => {
  let host: HTMLElement;
  beforeEach(() => {
    host = document.createElement("div");
    document.body.appendChild(host);
    window.localStorage.clear();
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
  });
  afterEach(() => {
    host.remove();
    vi.unstubAllGlobals();
  });

  it("both dictionaries load on demand and have identical keys", async () => {
    const ar = await loadDictionary("ar");
    const en = await loadDictionary("en");
    expect(Object.keys(ar).sort()).toEqual(Object.keys(en).sort());
    expect(getDictionary("ar")).toBe(ar);
  });

  it("the virtual per-language modules equal the blocks of translations.ts", async () => {
    const ar = (await import("virtual:i18n-ar")).default;
    const en = (await import("virtual:i18n-en")).default;
    expect(ar).toEqual(TRANSLATIONS.ar);
    expect(en).toEqual(TRANSLATIONS.en);
    expect(Object.keys(ar).length).toBeGreaterThan(800);
  });

  it("shows Arabic RTL by default, then switches to English LTR and back", async () => {
    const root = createRoot(host);
    await act(async () => { root.render(<I18nProvider><Probe /></I18nProvider>); });
    await flush();
    expect(q(host, "label").textContent).toBe(TRANSLATIONS.ar.languageLabel);
    expect(q(host, "dir").textContent).toBe("rtl");
    expect(document.documentElement.dir).toBe("rtl");

    await act(async () => { q(host, "to-en").click(); });
    await flush();
    expect(q(host, "lang").textContent).toBe("en");
    expect(q(host, "label").textContent).toBe(TRANSLATIONS.en.languageLabel);
    expect(document.documentElement.dir).toBe("ltr");
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem("ai_pref_lang")).toBe("en");

    await act(async () => { q(host, "to-ar").click(); });
    await flush();
    expect(q(host, "label").textContent).toBe(TRANSLATIONS.ar.languageLabel);
    expect(document.documentElement.dir).toBe("rtl");
    act(() => root.unmount());
  });

  it("starts in English when English is saved", async () => {
    window.localStorage.setItem("ai_pref_lang", "en");
    const root = createRoot(host);
    await act(async () => { root.render(<I18nProvider><Probe /></I18nProvider>); });
    await flush();
    expect(q(host, "label").textContent).toBe(TRANSLATIONS.en.languageLabel);
    expect(document.documentElement.dir).toBe("ltr");
    act(() => root.unmount());
  });

  it("waits for a missing dictionary instead of rendering raw keys", async () => {
    // Simulate a cold cache by loading through a fresh registry state.
    const saved = getDictionary("en")!;
    registerDictionary("en", undefined as never);
    window.localStorage.setItem("ai_pref_lang", "en");
    const root = createRoot(host);
    await act(async () => { root.render(<I18nProvider><Probe /></I18nProvider>); });
    await flush();
    expect(q(host, "label").textContent).toBe(TRANSLATIONS.en.languageLabel);
    expect(q(host, "label").textContent).not.toBe("languageLabel");
    registerDictionary("en", saved);
    act(() => root.unmount());
  });

  it("crash/404 static copy matches the full dictionaries", () => {
    for (const lang of ["ar", "en"] as const) {
      for (const [k, v] of Object.entries(ERROR_SCREEN_COPY[lang])) {
        expect((TRANSLATIONS[lang] as Record<string, string>)[k]).toBe(v);
      }
    }
  });

  it("App does not import the combined table as a value", () => {
    expect(appSource).not.toMatch(/import \{[^}]*TRANSLATIONS[^}]*\} from/);
  });
});

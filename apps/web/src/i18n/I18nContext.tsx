import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { safeGet, safeSet } from "../safeStorage";
import type { Lang, TranslationKey } from "./translations";
import { getDictionary, loadDictionary } from "./dictionaries";
import { apiFetch, hasSessionHint } from "../api/client";

// W29/P14: language/theme (+ persona tone, read by the settings screen) persist
// server-side per user so they follow the account across devices. localStorage
// stays the pre-login and offline fallback; a server value wins when present.
type ServerPrefs = { pref_lang: Lang | null; pref_theme: Theme | null; persona_tone: number | null };

async function fetchServerPrefs(): Promise<ServerPrefs | null> {
  try {
    return await apiFetch<ServerPrefs>("/users/me/preferences");
  } catch {
    // Logged out or offline: localStorage values stay in effect.
    return null;
  }
}

function pushServerPref(key: string, value: string): void {
  // Fire-and-forget; localStorage already holds the value if this fails.
  void apiFetch("/users/me/preferences", { method: "PUT", body: JSON.stringify({ key, value }) }).catch(() => undefined);
}

export type Theme = "day" | "night";

interface I18nContextValue {
  lang: Lang;
  dir: "rtl" | "ltr";
  theme: Theme;
  setLang: (lang: Lang) => void;
  setTheme: (theme: Theme) => void;
  t: (key: TranslationKey) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = typeof window !== "undefined" ? safeGet("ai_pref_lang") : null;
    return saved === "en" ? "en" : "ar";
  });
  const [theme, setThemeState] = useState<Theme>(() => {
    const saved = typeof window !== "undefined" ? safeGet("ai_pref_theme") : null;
    if (saved === "day" || saved === "light") return "day";
    if (saved === "night" || saved === "dark") return "night";
    // OS preference is only the default until the user picks explicitly.
    const prefersDark = typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    return prefersDark ? "night" : "day";
  });

  const dir: "rtl" | "ltr" = lang === "ar" ? "rtl" : "ltr";

  // Only the active language is downloaded. `lang` always names a language
  // whose dictionary is already loaded, so t() never reads a missing table:
  // a switch loads the new dictionary first, then flips lang and dir together.
  const [ready, setReady] = useState(() => getDictionary(lang) !== undefined);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    if (ready) return;
    let cancelled = false;
    loadDictionary(lang).then(() => {
      if (!cancelled) setReady(true);
    }, () => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const requestLang = (next: Lang) => {
    void loadDictionary(next).then(() => {
      if (mounted.current) setLangState(next);
    }, () => undefined);
  };

  const requestLangRef = useRef<(next: Lang) => void>(() => undefined);
  // Pull server-persisted prefs on mount and right after login (a30:auth).
  useEffect(() => {
    let cancelled = false;
    async function load(force = false) {
      // W12: skip the preferences call (and its 401) when no session can exist.
      // a30:auth passes force=true: auth was just confirmed, so the hint check
      // would only exclude cookie-only sessions on cross-origin deployments.
      if (!force && !hasSessionHint()) return;
      const prefs = await fetchServerPrefs();
      if (cancelled || !prefs) return;
      if (prefs.pref_lang === "ar" || prefs.pref_lang === "en") requestLangRef.current(prefs.pref_lang);
      if (prefs.pref_theme === "day" || prefs.pref_theme === "night") {
        safeSet("ai_pref_theme", prefs.pref_theme);
        setThemeState(prefs.pref_theme);
      }
    }
    void load();
    const onAuth = (e: Event) => {
      if ((e as CustomEvent<boolean>).detail) void load(true);
    };
    window.addEventListener("a30:auth", onAuth);
    return () => {
      cancelled = true;
      window.removeEventListener("a30:auth", onAuth);
    };
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = dir;
    safeSet("ai_pref_lang", lang);
  }, [lang, dir]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    // Keep the browser/PWA chrome colour in step with the chosen theme.
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "night" ? "#0d1117" : "#1e3a5f");
  }, [theme]);

  const value: I18nContextValue = {
    lang,
    dir,
    theme,
    setLang: (next: Lang) => {
      requestLang(next);
      pushServerPref("pref_lang", next);
    },
    setTheme: (next: Theme) => {
      safeSet("ai_pref_theme", next);
      setThemeState(next);
      pushServerPref("pref_theme", next);
    },
    t: (key: TranslationKey) => getDictionary(lang)?.[key] ?? key,
  };

  requestLangRef.current = requestLang;
  // Blank for the few ms until the first dictionary arrives (main.tsx starts that request before React renders).
  if (!ready) return null;
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used within I18nProvider");
  return ctx;
}

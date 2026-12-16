import type { Lang, TranslationKey } from "./translations";

export type Dictionary = Readonly<Record<TranslationKey, string>>;

const cache: Partial<Record<Lang, Dictionary>> = {};
const inflight: Partial<Record<Lang, Promise<Dictionary>>> = {};

export function registerDictionary(lang: Lang, dict: Dictionary): void {
  cache[lang] = dict;
}

/** Synchronous read of an already loaded dictionary. */
export function getDictionary(lang: Lang): Dictionary | undefined {
  return cache[lang];
}

/** Load one language on demand; concurrent calls share one request. */
export function loadDictionary(lang: Lang): Promise<Dictionary> {
  const hit = cache[lang];
  if (hit) return Promise.resolve(hit);
  const pending = inflight[lang];
  if (pending) return pending;
  const next: Promise<Dictionary> = (lang === "ar"
    ? import("virtual:i18n-ar").then((m) => m.default as unknown as Dictionary)
    : import("virtual:i18n-en").then((m) => m.default as unknown as Dictionary)
  ).then((dict) => {
    cache[lang] = dict;
    delete inflight[lang];
    return dict;
  }, (err) => {
    delete inflight[lang];
    throw err;
  });
  inflight[lang] = next;
  return next;
}

export function savedLang(): Lang {
  try {
    return window.localStorage.getItem("ai_pref_lang") === "en" ? "en" : "ar";
  } catch {
    return "ar";
  }
}

import { describe, expect, it } from "vitest";
import { documentTitleFor, SCREEN_TITLE_KEY } from "./screenTitle";
import { TRANSLATIONS, type TranslationKey } from "./i18n/translations";

const t = (lang: "ar" | "en") => (key: TranslationKey) => TRANSLATIONS[lang][key];

describe("screenTitle", () => {
  it("every screen's title key exists in both dictionaries", () => {
    const ids = Object.keys(SCREEN_TITLE_KEY) as (keyof typeof SCREEN_TITLE_KEY)[];
    expect(ids.length).toBeGreaterThanOrEqual(19);
    for (const id of ids) {
      const key = SCREEN_TITLE_KEY[id];
      expect(TRANSLATIONS.ar[key], `ar.${key}`).toBeTruthy();
      expect(TRANSLATIONS.en[key], `en.${key}`).toBeTruthy();
    }
  });
  it("document title is the app name before sign-in and the screen after", () => {
    expect(documentTitleFor(false, "memory", t("ar"))).toBe(TRANSLATIONS.ar.appShortTitle);
    expect(documentTitleFor(true, "memory", t("ar"))).toBe(`${TRANSLATIONS.ar.navMemory} · ${TRANSLATIONS.ar.appShortTitle}`);
    expect(documentTitleFor(true, "memory", t("en"))).toBe(`${TRANSLATIONS.en.navMemory} · ${TRANSLATIONS.en.appShortTitle}`);
  });
});

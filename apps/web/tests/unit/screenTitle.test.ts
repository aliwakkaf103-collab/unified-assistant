import { describe, expect, it } from "vitest";
import { TRANSLATIONS, type Lang } from "../../src/i18n/translations";
import { SCREEN_TITLE_KEY, documentTitleFor } from "../../src/screenTitle";

const AR = /[\u0600-\u06FF]/;
const langs: Lang[] = ["ar", "en"];
const tFor = (lang: Lang) => (key: keyof typeof TRANSLATIONS.ar) => TRANSLATIONS[lang][key];

describe("document title per screen", () => {
  for (const lang of langs) {
    const t = tFor(lang);
    it(`signed-out title uses the app name (${lang})`, () => {
      expect(documentTitleFor(false, "conversations", t)).toBe(t("appShortTitle"));
    });
    for (const [screen, key] of Object.entries(SCREEN_TITLE_KEY)) {
      it(`${screen} has a localised, non-empty title (${lang})`, () => {
        const label = TRANSLATIONS[lang][key];
        expect(label.trim().length).toBeGreaterThan(0);
        const title = documentTitleFor(true, screen as keyof typeof SCREEN_TITLE_KEY, t);
        expect(title).toBe(`${label} · ${t("appShortTitle")}`);
        if (lang === "ar") expect(label).toMatch(AR);
        else expect(label).not.toMatch(AR);
      });
    }
  }

  it("screens have distinct titles within a language", () => {
    for (const lang of langs) {
      const labels = Object.values(SCREEN_TITLE_KEY).map((k) => TRANSLATIONS[lang][k]);
      expect(new Set(labels).size).toBe(labels.length);
    }
  });
});

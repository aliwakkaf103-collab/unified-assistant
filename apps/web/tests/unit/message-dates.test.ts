import { afterEach, describe, expect, it, vi } from "vitest";
import { dayLabel, bubbleTime, bubbleTimeDir } from "../../src/screens/ConversationsScreen";
import { TRANSLATIONS, type Lang, type TranslationKey } from "../../src/i18n/translations";

const NOW = new Date("2026-12-03T12:00:00").getTime(); // local noon

function tFor(lang: Lang) {
  return (key: TranslationKey) => TRANSLATIONS[lang][key];
}

describe("dayLabel", () => {
  it("labels today, yesterday and older dates in Arabic", () => {
    const t = tFor("ar");
    expect(dayLabel(new Date(NOW - 3600000).toISOString(), NOW, t, "ar")).toBe("اليوم");
    expect(dayLabel(new Date(NOW - 20 * 3600000).toISOString(), NOW, t, "ar")).toBe("أمس");
    const older = dayLabel(new Date(NOW - 5 * 86400000).toISOString(), NOW, t, "ar");
    expect(older).not.toBe("اليوم");
    expect(older).not.toBe("أمس");
    expect(older.length).toBeGreaterThan(3);
  });
  it("labels today and yesterday in English", () => {
    const t = tFor("en");
    expect(dayLabel(new Date(NOW - 3600000).toISOString(), NOW, t, "en")).toBe("Today");
    expect(dayLabel(new Date(NOW - 20 * 3600000).toISOString(), NOW, t, "en")).toBe("Yesterday");
  });
  it("returns empty for invalid input", () => {
    expect(dayLabel("junk", NOW, tFor("ar"), "ar")).toBe("");
  });
});

describe("bubbleTime", () => {
  it("formats HH:MM in both locales and rejects invalid input", () => {
    expect(bubbleTime("2026-12-03T09:05:00", "ar")).toBe("09:05");
    expect(bubbleTime("2026-12-03T23:47:00", "ar")).toBe("23:47");
    expect(bubbleTime("2026-12-03T09:05:00", "en")).toBe("09:05");
    expect(bubbleTime("junk", "ar")).toBe("");
  });
});

describe("bubbleTimeDir", () => {
  it("keeps the Arabic clock on an LTR baseline and leaves English alone", () => {
    expect(bubbleTimeDir("ar")).toBe("ltr");
    expect(bubbleTimeDir("en")).toBeUndefined();
  });
});

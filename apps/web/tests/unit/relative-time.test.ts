import { afterEach, describe, expect, it, vi } from "vitest";
import { relativeTime } from "../../src/screens/CoreScreens";
import { TRANSLATIONS, type Lang, type TranslationKey } from "../../src/i18n/translations";

const NOW = new Date("2026-12-03T12:00:00Z");

function tFor(lang: Lang) {
  return (key: TranslationKey) => TRANSLATIONS[lang][key];
}
const minutesAgo = (n: number) => new Date(NOW.getTime() - n * 60000).toISOString();

describe("relativeTime (Arabic plurals + Eastern digits)", () => {
  afterEach(() => {
    vi.useRealTimers();
  });
  it("renders just now / singular / dual / few / many in Arabic", () => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
    const t = tFor("ar");
    expect(relativeTime(minutesAgo(0), t, "ar")).toBe("هلّق");
    expect(relativeTime(minutesAgo(1), t, "ar")).toBe("منذ دقيقة");
    expect(relativeTime(minutesAgo(2), t, "ar")).toBe("منذ دقيقتين");
    expect(relativeTime(minutesAgo(5), t, "ar")).toBe("منذ 5 دقايق");
    expect(relativeTime(minutesAgo(10), t, "ar")).toBe("منذ 10 دقايق");
    expect(relativeTime(minutesAgo(11), t, "ar")).toBe("منذ 11 دقيقة");
    expect(relativeTime(minutesAgo(45), t, "ar")).toBe("منذ 45 دقيقة");
  });
  it("renders hour forms in Arabic", () => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
    const t = tFor("ar");
    expect(relativeTime(minutesAgo(60), t, "ar")).toBe("منذ ساعة");
    expect(relativeTime(minutesAgo(120), t, "ar")).toBe("منذ ساعتين");
    expect(relativeTime(minutesAgo(180), t, "ar")).toBe("منذ 3 ساعات");
    expect(relativeTime(minutesAgo(60 * 13), t, "ar")).toBe("منذ 13 ساعة");
  });
  it("uses Western digits and English words in English", () => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
    const t = tFor("en");
    expect(relativeTime(minutesAgo(0), t, "en")).toBe("just now");
    expect(relativeTime(minutesAgo(1), t, "en")).toBe("1 minute ago");
    expect(relativeTime(minutesAgo(5), t, "en")).toBe("5 minutes ago");
    expect(relativeTime(minutesAgo(60), t, "en")).toBe("1 hour ago");
    expect(relativeTime(minutesAgo(180), t, "en")).toBe("3 hours ago");
  });
  it("falls back to a date beyond 24 hours and to empty for invalid input", () => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
    const t = tFor("ar");
    const twoDaysAgo = new Date(NOW.getTime() - 48 * 3600000).toISOString();
    expect(relativeTime(twoDaysAgo, t, "ar")).not.toContain("منذ");
    expect(relativeTime("not-a-date", t, "ar")).toBe("");
  });
});

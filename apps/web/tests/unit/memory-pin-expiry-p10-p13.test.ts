import { describe, expect, it } from "vitest";
import { expiryIsoFromDate, isPinned, tomorrowInput } from "../../src/screens/memoryPinExpiry";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("P10/P13 memory pin and expiry helpers", () => {
  it("turns a calendar day into the end of that local day", () => {
    const iso = expiryIsoFromDate("2030-06-15");
    const d = new Date(iso);
    expect([d.getFullYear(), d.getMonth() + 1, d.getDate(), d.getHours(), d.getMinutes()]).toEqual([2030, 6, 15, 23, 59]);
    expect(expiryIsoFromDate("")).toBe("");
    expect(expiryIsoFromDate("15/06/2030")).toBe("");
  });
  it("min date is tomorrow, Western digits, month rollover", () => {
    expect(tomorrowInput(new Date(2030, 0, 31, 12))).toBe("2030-02-01");
    expect(tomorrowInput(new Date(2030, 11, 31, 23, 59))).toBe("2031-01-01");
  });
  it("reads pinned from PG booleans and SQLite ints", () => {
    expect(isPinned({ pinned: true })).toBe(true);
    expect(isPinned({ pinned: 1 })).toBe(true);
    expect(isPinned({ pinned: 0 })).toBe(false);
    expect(isPinned({})).toBe(false);
  });
  it("has AR and EN text for the new keys", () => {
    for (const k of ["memoryPin", "memoryUnpin", "memoryPinnedBadge", "memoryExpiryButton", "memoryExpiresOn", "memoryExpiryClear"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
    expect(TRANSLATIONS.en.memoryExpiresOn).toContain("{date}");
    expect(TRANSLATIONS.ar.memoryExpiresOn).toContain("{date}");
  });
});

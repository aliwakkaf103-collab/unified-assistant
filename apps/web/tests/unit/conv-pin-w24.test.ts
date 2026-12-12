import { describe, expect, it } from "vitest";
import { isPinned } from "../../src/screens/ConversationsScreen";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("W24 isPinned", () => {
  it("reads PG booleans and SQLite 0/1 the same way", () => {
    expect(isPinned({ pinned: true })).toBe(true);
    expect(isPinned({ pinned: 1 })).toBe(true);
    expect(isPinned({ pinned: "1" })).toBe(true);
    expect(isPinned({ pinned: false })).toBe(false);
    expect(isPinned({ pinned: 0 })).toBe(false);
    expect(isPinned({})).toBe(false);
    expect(isPinned(null)).toBe(false);
  });
  it("pin strings exist in Arabic and English", () => {
    for (const k of ["pinConv", "unpinConv", "pinnedConv"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

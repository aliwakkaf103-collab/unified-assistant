import { describe, expect, it } from "vitest";
import { expiryIsoFromDate, isPinned, tomorrowInput } from "./memoryPinExpiry";

describe("memoryPinExpiry", () => {
  it("turns a calendar day into the end of that local day as an ISO instant", () => {
    const iso = expiryIsoFromDate("2026-12-10");
    expect(iso).toMatch(/^2026-12-1[01]T\d{2}:59:00\.000Z$/); // exact Z time depends on the local offset
    const d = new Date(iso);
    expect(d.getMinutes()).toBe(59);
    expect(d.getSeconds()).toBe(0);
    expect(d.getHours()).toBe(23);
  });

  it("rejects malformed days with an empty string", () => {
    expect(expiryIsoFromDate("")).toBe("");
    expect(expiryIsoFromDate("10/12/2026")).toBe("");
    expect(expiryIsoFromDate("2026-2-3")).toBe("");
    expect(expiryIsoFromDate("not a date")).toBe("");
  });

  it("tomorrowInput is the next local day as YYYY-MM-DD, with zero padding", () => {
    expect(tomorrowInput(new Date(2026, 0, 5, 12, 0, 0))).toBe("2026-01-06");
    expect(tomorrowInput(new Date(2026, 0, 31, 12, 0, 0))).toBe("2026-02-01");
    expect(tomorrowInput(new Date(2026, 11, 31, 12, 0, 0))).toBe("2027-01-01");
  });

  it("isPinned accepts both the boolean and the numeric truthy forms the API returns", () => {
    expect(isPinned({ pinned: true })).toBe(true);
    expect(isPinned({ pinned: 1 })).toBe(true);
    expect(isPinned({ pinned: "1" })).toBe(true);
    expect(isPinned({ pinned: false })).toBe(false);
    expect(isPinned({ pinned: 0 })).toBe(false);
    expect(isPinned({})).toBe(false);
  });
});

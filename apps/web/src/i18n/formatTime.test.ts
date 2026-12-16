import { describe, expect, it } from "vitest";
import { formatDate, formatDateTime } from "./formatTime";

describe("formatTime", () => {
  it("formats a UTC ISO instant in the viewer's language with Western digits", () => {
    const ar = formatDateTime("2026-12-09T01:30:00Z", "ar");
    const en = formatDateTime("2026-12-09T01:30:00Z", "en");
    // Western digits in both languages (product decision: ar-u-nu-latn).
    expect(ar).toMatch(/2026/);
    expect(en).toMatch(/2026/);
    expect(ar).not.toMatch(/[٠-٩]/);
  });
  it("formatDate drops the time part", () => {
    const d = formatDate("2026-12-09T01:30:00Z", "en");
    expect(d).toMatch(/2026/);
    expect(d).not.toMatch(/:/);
  });
  it("returns unparseable input unchanged instead of 'Invalid Date'", () => {
    expect(formatDateTime("not-a-date", "en")).toBe("not-a-date");
    expect(formatDate("not-a-date", "ar")).toBe("not-a-date");
    expect(formatDateTime("", "en")).toBe("");
    expect(formatDateTime(null, "en")).toBe("");
    expect(formatDateTime(undefined, "ar")).toBe("");
  });
});

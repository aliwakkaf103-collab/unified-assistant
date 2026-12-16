import { describe, expect, it } from "vitest";
import { bellBadgeText } from "./chrome";

describe("bellBadgeText", () => {
  it("shows Eastern Arabic digits in Arabic and ASCII in English", () => {
    expect(bellBadgeText(7, "ar")).toBe("7");
    expect(bellBadgeText(7, "en")).toBe("7");
    expect(bellBadgeText(42, "ar")).toBe("42");
  });
  it("caps at 99+", () => {
    expect(bellBadgeText(99, "en")).toBe("99");
    expect(bellBadgeText(100, "en")).toBe("99+");
    expect(bellBadgeText(250, "ar")).toBe("99+");
  });
});

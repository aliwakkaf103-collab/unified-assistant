import { describe, expect, it } from "vitest";
import { formatUsd } from "./formatUsd";

describe("formatUsd", () => {
  it("formats with default 2 digits", () => expect(formatUsd(1.234)).toBe("$1.23"));
  it("honours digits", () => expect(formatUsd(0.00123, 4)).toBe("$0.0012"));
  it("treats missing and non-finite as zero", () => {
    expect(formatUsd(undefined)).toBe("$0.00");
    expect(formatUsd(null, 4)).toBe("$0.0000");
    expect(formatUsd(NaN)).toBe("$0.00");
  });
  it("accepts numeric strings", () => expect(formatUsd("2.5")).toBe("$2.50"));
});

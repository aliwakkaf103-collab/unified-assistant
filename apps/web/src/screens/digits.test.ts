import { describe, expect, it } from "vitest";
import { localizeDigits, localizeDigitsText } from "./digits";

// Product decision: Western digits everywhere, in both languages. These pin
// that decision so a future "Arabic-Indic digits" idea cannot slip in by accident.
describe("digits", () => {
  it("numbers stay Western in both languages", () => {
    expect(localizeDigits(12, "ar")).toBe("12");
    expect(localizeDigits(12, "en")).toBe("12");
    expect(localizeDigits(0, "ar")).toBe("0");
  });
  it("pre-formatted text keeps its zero padding", () => {
    expect(localizeDigitsText("09:41", "ar")).toBe("09:41");
    expect(localizeDigitsText("09:41", "en")).toBe("09:41");
  });
});

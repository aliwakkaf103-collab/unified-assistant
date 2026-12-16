import { describe, expect, it } from "vitest";
import appSource from "../App.tsx?raw";
import chromeSource from "../components/chrome.tsx?raw";
import { localizeDigits, localizeDigitsText } from "./digits";
import { RISK_KEYS } from "./riskKeys";

// Bundle-size guard: the shell must not statically import the heavy screens,
// or the login page pays for them again.
describe("heavy screens stay out of the first bundle", () => {
  it("App.tsx loads the heavy screens lazily", () => {
    for (const mod of ["ConversationsScreen", "CoreScreens", "KnowledgeAndGovernanceScreens"]) {
      expect(appSource).not.toMatch(new RegExp(`^import .* from "\\./screens/${mod}"`, "m"));
      expect(appSource).toContain(`import("./screens/${mod}")`);
    }
  });
  it("chrome.tsx takes digit helpers from the light digits module", () => {
    expect(chromeSource).toContain('from "../screens/digits"');
    expect(chromeSource).not.toContain("screens/CoreScreens");
  });
  it("helpers keep their behaviour", () => {
    expect(localizeDigits(7, "ar")).toBe("7");
    expect(localizeDigitsText("09:41", "ar")).toBe("09:41");
    expect(RISK_KEYS.high).toBe("riskHigh");
  });
});

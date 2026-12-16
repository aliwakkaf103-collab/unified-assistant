import { describe, expect, it } from "vitest";
import { agentDisplayName, localizeNumberText } from "./agentLabels";

describe("agentDisplayName", () => {
  it("uses the Arabic name in Arabic", () => {
    expect(agentDisplayName({ agent_key: "research", name_ar: "وكيل البحث" }, "ar")).toBe("وكيل البحث");
  });
  it("falls back to the key in Arabic when no name exists", () => {
    expect(agentDisplayName({ agent_key: "research" }, "ar")).toBe("research");
  });
  it("shows a readable title from the key in English", () => {
    expect(agentDisplayName({ agent_key: "data_analyst", name_ar: "وكيل" }, "en")).toBe("Data Analyst");
    expect(agentDisplayName({ agent_key: "comms-agent" }, "en")).toBe("Comms Agent");
  });
  it("handles a missing key", () => {
    expect(agentDisplayName({}, "en")).toBe("");
  });
});

describe("localizeNumberText", () => {
  it("converts digits and the decimal point in Arabic", () => {
    expect(localizeNumberText("0.50", "ar")).toBe("0.50");
    expect(localizeNumberText(12, "ar")).toBe("12");
  });
  it("leaves English untouched and tolerates null", () => {
    expect(localizeNumberText("0.50", "en")).toBe("0.50");
    expect(localizeNumberText(null, "ar")).toBe("");
  });
});

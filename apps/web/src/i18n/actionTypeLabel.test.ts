import { describe, expect, it } from "vitest";
import { ACTION_TYPE_LABELS, actionTypeLabel } from "./actionTypeLabel";

describe("actionTypeLabel", () => {
  it("translates known types in both languages", () => {
    expect(actionTypeLabel("research", "ar")).toMatch(/[\u0600-\u06FF]/);
    expect(actionTypeLabel("soc.isolate_device", "en")).toBe("Isolate device");
  });
  it("unknown values pass through, empty is empty", () => {
    expect(actionTypeLabel("weird.type", "ar")).toBe("weird.type");
    expect(actionTypeLabel(undefined, "ar")).toBe("");
  });
  it("every AR label is Arabic and differs from EN", () => {
    for (const [k, v] of Object.entries(ACTION_TYPE_LABELS)) {
      expect(v.ar, k).toMatch(/[\u0600-\u06FF]/);
      expect(v.ar).not.toBe(v.en);
    }
  });
});

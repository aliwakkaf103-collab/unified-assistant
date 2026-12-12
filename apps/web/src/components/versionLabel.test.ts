import { describe, expect, it } from "vitest";
import { versionLabel } from "./versionLabel";

describe("versionLabel", () => {
  it("prefixes a real version", () => { expect(versionLabel(3)).toBe("v3"); expect(versionLabel("1.2")).toBe("v1.2"); });
  it("is empty when missing, never 'vundefined'", () => {
    for (const v of [undefined, null, ""]) expect(versionLabel(v)).toBe("");
  });
});

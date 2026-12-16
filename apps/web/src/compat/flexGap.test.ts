import { describe, expect, it } from "vitest";
import { gapPlan } from "./flexGap";

describe("flex gap fallback plan", () => {
  it("row: spacing before every child except the first, on the inline-start side", () => {
    expect(gapPlan("row", "nowrap", 8, 0)).toEqual([{ side: "inline-start", value: 8, skipFirst: true }]);
  });
  it("row-reverse: spacing flips to the inline-end side so it still sits between children", () => {
    expect(gapPlan("row-reverse", "nowrap", 8, 0)).toEqual([{ side: "inline-end", value: 8, skipFirst: true }]);
  });
  it("column uses the row gap on the block axis", () => {
    expect(gapPlan("column", "nowrap", 0, 12)).toEqual([{ side: "block-start", value: 12, skipFirst: true }]);
    expect(gapPlan("column-reverse", "nowrap", 0, 12)).toEqual([{ side: "block-end", value: 12, skipFirst: true }]);
  });
  it("wrapping rows give each child trailing space on both axes", () => {
    expect(gapPlan("row", "wrap", 6, 10)).toEqual([
      { side: "inline-end", value: 6, skipFirst: false },
      { side: "block-end", value: 10, skipFirst: false },
    ]);
  });
  it("no gap means no work", () => {
    expect(gapPlan("row", "nowrap", 0, 0)).toEqual([]);
  });
  it("uses logical sides only, so it stays right in RTL", () => {
    const sides = [gapPlan("row", "wrap", 4, 4), gapPlan("column", "nowrap", 0, 4)].flat().map((p) => p.side);
    expect(sides.every((s) => s.startsWith("inline-") || s.startsWith("block-"))).toBe(true);
  });
});

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
// @ts-expect-error plain .mjs audit script, no types
import { audit, ratio } from "../../scripts/contrast-audit.mjs";

const css = readFileSync(resolve(__dirname, "../../src/styles/tokens.css"), "utf8");
const rows = audit(css) as { theme: string; fg: string; bg: string; min: number; ratio: number; pass: boolean }[];

describe("colour contrast AA (tokens.css)", () => {
  it("measures both themes", () => {
    expect(new Set(rows.map((r) => r.theme))).toEqual(new Set(["day", "night"]));
    expect(rows.length).toBeGreaterThanOrEqual(40);
  });
  it("computes known WCAG ratios", () => {
    expect(ratio("#000000", "#ffffff")).toBeCloseTo(21, 1);
    expect(ratio("#777777", "#ffffff")).toBeCloseTo(4.48, 1);
  });
  for (const r of rows)
    it(`${r.theme}: ${r.fg} on ${r.bg} >= ${r.min}:1`, () => {
      expect(r.ratio, `${r.ratio}`).toBeGreaterThanOrEqual(r.min);
    });
});

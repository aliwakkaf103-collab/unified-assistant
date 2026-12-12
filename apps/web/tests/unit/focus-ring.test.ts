import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const read = (f: string) => readFileSync(resolve(__dirname, "../../src/styles", f), "utf8");
const tokens = read("tokens.css");
const css = read("global.css");

function lum(hex: string) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const ratio = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};
function theme(name: "day" | "night") {
  const block = name === "day" ? tokens.split('[data-theme="night"]')[0] : tokens.split('[data-theme="night"]')[1].split("}")[0];
  const get = (v: string) => block.match(new RegExp(`--${v}:\\s*(#[0-9a-fA-F]{6})`))![1];
  return { ring: get("focus-ring-color"), bg: get("bg"), surface: get("surface") };
}

describe("focus-visible ring", () => {
  for (const name of ["day", "night"] as const) {
    it(`${name} ring has >= 3:1 contrast against bg and surface (WCAG 1.4.11)`, () => {
      const t = theme(name);
      expect(ratio(t.ring, t.bg)).toBeGreaterThanOrEqual(3);
      expect(ratio(t.ring, t.surface)).toBeGreaterThanOrEqual(3);
    });
  }

  it("global :focus-visible applies the ring token", () => {
    expect(css).toMatch(/:focus-visible\s*\{[^}]*box-shadow:\s*var\(--focus-ring\)/);
  });

  it("forced-colors mode gets a real outline", () => {
    const m = css.match(/@media \(forced-colors: active\)\s*\{[\s\S]*?\n\}/);
    expect(m).not.toBeNull();
    expect(m![0]).toContain(":focus-visible");
    expect(m![0]).toMatch(/outline:\s*2px solid Highlight/);
  });

  it("no rule removes outline without a replacement ring", () => {
    const rules = [...css.matchAll(/([^{}]+)\{([^{}]*outline:\s*none[^{}]*)\}/g)];
    for (const [, sel, body] of rules) {
      const ok = body.includes("--focus-ring") || /^\s*\.main-content:focus\s*$/.test(sel);
      expect(ok, `outline:none without ring on: ${sel.trim()}`).toBe(true);
    }
  });
});

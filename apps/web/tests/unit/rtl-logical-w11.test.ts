import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";

// W11: physical left/right in styles breaks RTL (Arabic is the default
// language). Use margin-inline-*, padding-inline-*, inset-inline-*, text-align:
// start/end. Baselines are fixed counts so the sweep cannot regress.
const stylesDir = resolve(__dirname, "../../src/styles");
const css = readdirSync(stylesDir)
  .filter((f) => f.endsWith(".css"))
  .map((f) => readFileSync(join(stylesDir, f), "utf8"))
  .join("\n")
  .replace(/\/\*[\s\S]*?\*\//g, "");

function count(re: RegExp, text = css): number {
  return (text.match(re) ?? []).length;
}

describe("W11 logical properties in CSS", () => {
  it("has no physical margin/padding/border left/right", () => {
    expect(count(/(?:margin|padding|border)-(?:left|right)\b/g)).toBe(0);
  });
  it("has no text-align or float left/right", () => {
    expect(count(/text-align:\s*(?:left|right)\b/g)).toBe(0);
    expect(count(/float:\s*(?:left|right)\b/g)).toBe(0);
  });
  it("has no physical corner radii", () => {
    expect(count(/border-(?:top|bottom)-(?:left|right)-radius/g)).toBe(0);
  });
  it("keeps physical left:/right: only at the centering rule and in LTR+[dir=rtl] pairs", () => {
    // Chrome 83 drops the :lang()-lowered inset-inline-start/end, so one-sided offsets are written as
    // `right: X` plus `[dir="rtl"] sel { left: X; right: auto }` (3 declarations per pair) instead.
    const pairs = count(/\[dir="rtl"\][^{}]*\{\s*(?:left|right)\s*:/g);
    expect(count(/(?:^|[\s;{])(?:left|right)\s*:/g)).toBe(1 + 3 * pairs);
  });
  it("has no asymmetric four-value margin/padding shorthands", () => {
    const bad: string[] = [];
    for (const m of css.matchAll(/(?:^|[\s;{])(margin|padding)\s*:\s*([^;}]+)[;}]/g)) {
      const toks = m[2].match(/calc\((?:[^()]|\([^()]*\))*\)|[^\s]+/g) ?? [];
      if (toks.length === 4 && toks[1] !== toks[3]) bad.push(m[0].trim());
    }
    expect(bad).toEqual([]);
  });
  it("has no physical left/right inline styles in tsx", () => {
    const hits: string[] = [];
    const walk = (dir: string) => {
      for (const f of readdirSync(dir)) {
        const p = join(dir, f);
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.tsx$/.test(f) && !/\.test\./.test(f)) {
          if (/(?:margin|padding|border)(?:Left|Right)\b|textAlign:\s*"(?:left|right)"/.test(readFileSync(p, "utf8"))) hits.push(p);
        }
      }
    };
    walk(resolve(__dirname, "../../src"));
    expect(hits).toEqual([]);
  });
});

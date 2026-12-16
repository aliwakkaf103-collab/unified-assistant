// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync("src/styles/global.css", "utf8");

describe("B008 bottom tab active marker", () => {
  it("marks the active tab with a bar, not colour alone", () => {
    expect(css).toMatch(/\.bottom-tabs \.tab\.active::before\s*\{[^}]*height:\s*3px[^}]*background:\s*var\(--accent\)/);
    expect(css).toMatch(/\.bottom-tabs \.tab\s*\{\s*position:\s*relative;/);
  });
  it("keeps the W09 block last with a single @media after it", () => {
    const i = css.lastIndexOf("W09");
    expect(css.slice(i).match(/@media/g)?.length).toBe(1);
  });
});

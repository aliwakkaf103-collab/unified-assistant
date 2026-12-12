import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(__dirname, "../../src/styles/global.css"), "utf8");
const marker = css.indexOf("/* W09:");
const block = marker >= 0 ? css.slice(marker) : "";

function rule(selector: string): string {
  const esc = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const m = block.match(new RegExp(`(?:^|[,}\\s])${esc}\\s*(?:,[^{]*)?\\{([^}]*)\\}`));
  return m ? m[1] : "";
}

describe("W09 touch targets at 390px", () => {
  it("the sweep block exists, is mobile-scoped and is the last rule in the file", () => {
    expect(marker).toBeGreaterThan(0);
    expect(block).toMatch(/@media \(max-width: 480px\)/);
    expect(block.match(/@media/g)).toHaveLength(1);
  });

  it.each([
    ".icon-btn",
    ".nav-item",
    ".btn",
    ".page-header-actions .btn",
    ".btn-mini",
    ".conv-back",
    ".conv-toolbar .btn",
    ".attach-retry",
    ".conv-input",
    ".link-btn",
  ])("%s is at least 44px tall", (sel) => {
    expect(rule(sel)).toMatch(/min-height:\s*44px/);
  });

  it("square icon buttons are 44x44", () => {
    const r = rule(".icon-btn:not(.icon-btn-auto)");
    expect(r).toMatch(/width:\s*44px/);
    expect(r).toMatch(/height:\s*44px/);
  });

  it("never shrinks anything below 44px inside the block", () => {
    const sizes = [...block.matchAll(/(?:min-)?(?:height|width):\s*(\d+)px/g)].map((m) => Number(m[1]));
    expect(sizes.length).toBeGreaterThan(0);
    expect(Math.min(...sizes)).toBeGreaterThanOrEqual(44);
  });
});

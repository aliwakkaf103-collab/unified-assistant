// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// B006: long Latin titles in Arabic (RTL) conversation rows must truncate with an
// ellipsis instead of pushing the row wider. The CSS does the clipping; dir="auto"
// on the span keeps a Latin-only title's ellipsis and bidi order correct inside an
// RTL row. Both are pinned here so a later refactor cannot quietly drop them.
const css = readFileSync("src/styles/global.css", "utf8");
const screen = readFileSync("src/screens/ConversationsScreen.tsx", "utf8");

describe("B006: conversation title truncation", () => {
  it(".conv-title-line clips overflow with an ellipsis on one line", () => {
    const rule = new RegExp(String.raw`\.conv-title-line \{[^}]*\}`).exec(css)?.[0] ?? "";
    expect(rule).toContain("white-space: nowrap");
    expect(rule).toContain("overflow: hidden");
    expect(rule).toContain("text-overflow: ellipsis");
  });

  it("title spans carry dir=auto so Latin text truncates correctly in RTL rows", () => {
    const titles = screen.match(/className="conv-title-line" dir="auto"/g) ?? [];
    expect(titles.length).toBeGreaterThanOrEqual(2); // history row + main list row
  });
});

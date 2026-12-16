// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync("src/styles/global.css", "utf8");

describe("Remember button does not cover page content", () => {
  it("reserves bottom room for the fab on desktop and phone, except in immersive chat", () => {
    expect(css).toMatch(/\.app-shell:not\(\.chat-immersive\) \.main-content\s*\{\s*padding-bottom:\s*72px/);
    expect(css).toMatch(/@media \(max-width: 768px\)\s*\{\s*\.app-shell:not\(\.chat-immersive\) \.main-content\s*\{\s*padding-bottom:\s*calc\(58px \+ 16px \+ 56px/);
  });
  it("keeps W09 last with a single @media", () => {
    const i = css.lastIndexOf("W09");
    expect(css.slice(i).match(/@media/g)?.length).toBe(1);
  });
});

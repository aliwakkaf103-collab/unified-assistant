import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { IconPin } from "../components/icons";
// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";

describe("pinned conversation marker", () => {
  it("is an inline SVG, not an emoji glyph", () => {
    const html = renderToStaticMarkup(<IconPin />);
    expect(html).toContain("<svg");
    expect(html).toContain('aria-hidden="true"');
  });
  it("the conversations screen no longer renders the emoji", () => {
    const src = readFileSync("src/screens/ConversationsScreen.tsx", "utf8");
    expect(src).not.toContain("\u{1F4CC}");
    expect(src).toMatch(/className="conv-pin"[^>]*><IconPin/);
  });
});

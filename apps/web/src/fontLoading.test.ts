import { describe, expect, it } from "vitest";
import html from "../index.html?raw";

describe("web font loading", () => {
  it("does not block first paint and keeps display=swap and a noscript fallback", () => {
    // The stylesheet link is created by the inline theme script, not written as a
    // tag, so a strict script-src CSP needs no unsafe-hashes for inline handlers.
    expect(html).toContain('f.rel = "stylesheet"');
    expect(html).toMatch(/f\.href = "https:\/\/fonts\.googleapis\.com\/css2[^"]*display=swap"/);
    expect(html).toContain('f.media = "print"');
    expect(html).toMatch(/f\.onload = function \(\) \{\s*f\.media = "all";?\s*\}/);
    expect(html).not.toMatch(/<link[^>]*\sonload=/s);
    expect(html).toMatch(/<noscript>[\s\S]*fonts\.googleapis\.com\/css2[\s\S]*display=swap[\s\S]*<\/noscript>/);
    expect(html).toContain('rel="preconnect" href="https://fonts.gstatic.com"');
  });
});

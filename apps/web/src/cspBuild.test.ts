// @vitest-environment node
// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { createHash } from "node:crypto";
// @ts-expect-error -- @types/node is not installed
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
// @ts-expect-error -- @types/node is not installed
import { tmpdir } from "node:os";
// @ts-expect-error -- @types/node is not installed
import { join } from "node:path";
import { build } from "vite";
import { describe, expect, it } from "vitest";

// Regression: the CSP <meta> was hashed BEFORE the language-preload inline script was injected, so
// browsers blocked that script on the live site. Every inline script in the BUILT index.html must be
// covered by a hash in the built CSP.
describe("built index.html CSP", () => {
  it("covers every inline script with a sha256 hash", async () => {
    const out = mkdtempSync(join(tmpdir(), "a30-csp-"));
    try {
      await build({ logLevel: "silent", build: { outDir: out, emptyOutDir: true, sourcemap: false, minify: false, reportCompressedSize: false } });
      const html = readFileSync(join(out, "index.html"), "utf8");
      const csp = /http-equiv="Content-Security-Policy" content="([^"]*)"/.exec(html)?.[1] ?? "";
      expect(csp).toContain("script-src 'self'");
      const hashes = new Set([...csp.matchAll(/'sha256-([^']+)'/g)].map((m) => m[1]));
      const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
      expect(scripts.length).toBeGreaterThanOrEqual(2); // theme/fonts script + language preload
      for (const s of scripts) {
        const h = createHash("sha256").update(s).digest("base64");
        expect(hashes.has(h), `inline script not covered by CSP: ${s.slice(0, 60)}`).toBe(true);
      }
      // no inline event handlers or javascript: URLs that a script-src hash cannot cover
      expect(html).not.toMatch(/\son[a-z]+\s*=/i);
      expect(html).not.toMatch(/href\s*=\s*["']javascript:/i);
    } finally {
      rmSync(out, { recursive: true, force: true });
    }
  }, 60_000);
});

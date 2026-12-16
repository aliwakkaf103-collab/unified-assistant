// @ts-expect-error -- @types/node is not installed; vite/vitest resolve node builtins fine
import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import { buildCsp, inlineScripts, originOf } from "./csp";
import { cspMeta } from "../vite-csp";
import html from "../index.html?raw";

const sha256 = (s: string) => createHash("sha256").update(s).digest("base64");

describe("originOf", () => {
  it("returns the origin of an absolute URL and ignores the rest", () => {
    expect(originOf("https://api.example.test/api/v1")).toBe(
      "https://api.example.test",
    );
  });
  it("returns undefined for relative or missing values", () => {
    expect(originOf("/api/v1")).toBeUndefined();
    expect(originOf(undefined)).toBeUndefined();
    expect(originOf("")).toBeUndefined();
  });
});

describe("buildCsp", () => {
  it("locks down defaults and allows only hashed inline scripts", () => {
    const csp = buildCsp({ apiOrigin: "https://api.example.com", scriptHashes: ["abc123"] });
    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("script-src 'self' 'sha256-abc123' https://*.i.posthog.com");
    expect(csp).toContain("connect-src 'self' https://api.example.com https://*.i.posthog.com");
    expect(csp).toContain("style-src 'self' 'unsafe-inline' https://fonts.googleapis.com");
    expect(csp).toContain("font-src 'self' https://fonts.gstatic.com");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("base-uri 'self'");
    expect(csp).toContain("form-action 'self'");
    // frame-ancestors is ignored inside a <meta> tag; it ships as a header from render.yaml.
    expect(csp).not.toContain("frame-ancestors");
  });
  it("omits the API origin when the build uses a relative API path", () => {
    const csp = buildCsp({ apiOrigin: undefined, scriptHashes: [] });
    expect(csp).toContain("connect-src 'self' https://*.i.posthog.com");
  });
});

describe("inlineScripts", () => {
  it("extracts only attribute-less inline scripts", () => {
    const sample = `<script>one()</script><script type="module" src="/x.js"></script><script>\ntwo()\n</script>`;
    expect(inlineScripts(sample)).toEqual(["one()", "\ntwo()\n"]);
  });
});

describe("cspMeta vite plugin", () => {
  const runPlugin = (env: Record<string, string | undefined>, input: string) => {
    const plugin = cspMeta() as {
      configResolved: (c: { env: Record<string, string | undefined> }) => void;
      transformIndexHtml: { handler: (h: string, ctx: { bundle?: unknown }) => string };
    };
    plugin.configResolved({ env });
    return plugin.transformIndexHtml.handler(input, { bundle: {} });
  };

  it("inserts a meta CSP whose hashes match the inline scripts browsers will see", () => {
    const out = runPlugin({ VITE_API_URL: "https://api.example.test/api/v1" }, html);
    const meta = out.match(/<meta http-equiv="Content-Security-Policy" content="([^"]*)" \/>/)?.[1] ?? "";
    expect(meta).toContain("connect-src 'self' https://api.example.test");
    for (const script of inlineScripts(html)) {
      expect(meta).toContain(`'sha256-${sha256(script)}'`);
    }
    // Inserted right after the charset meta.
    expect(out.indexOf('http-equiv="Content-Security-Policy"')).toBeGreaterThan(-1);
    expect(out.indexOf('http-equiv="Content-Security-Policy"')).toBeLessThan(out.indexOf("<title>"));
  });

  it("is a no-op in dev (no bundle) and when VITE_CSP=off", () => {
    const plugin = cspMeta() as {
      configResolved: (c: { env: Record<string, string | undefined> }) => void;
      transformIndexHtml: { handler: (h: string, ctx: { bundle?: unknown }) => string };
    };
    plugin.configResolved({ env: {} });
    expect(plugin.transformIndexHtml.handler(html, {})).toBe(html);
    plugin.configResolved({ env: { VITE_CSP: "off" } });
    expect(plugin.transformIndexHtml.handler(html, { bundle: {} })).toBe(html);
  });
});

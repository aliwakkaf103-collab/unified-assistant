// @ts-expect-error -- @types/node is not installed; vite/vitest resolve node builtins fine
import { createHash } from "node:crypto";
import { buildCsp, inlineScripts, originOf } from "./src/csp";

// Build-only: adds the CSP <meta> with hashes of the final inline scripts.
// Set VITE_CSP=off to build without it (escape hatch if a deploy must roll back fast).
export function cspMeta() {
  let apiOrigin: string | undefined;
  let off = false;
  return {
    name: "csp-meta",
    configResolved(config: { env: Record<string, string | undefined> }) {
      apiOrigin = originOf(config.env.VITE_API_URL);
      off = config.env.VITE_CSP === "off";
    },
    transformIndexHtml: {
      order: "post" as const,
      handler(html: string, ctx: { bundle?: unknown }) {
        if (!ctx.bundle || off) return html; // dev server needs inline HMR scripts
        const hashes = inlineScripts(html).map((s) => createHash("sha256").update(s).digest("base64"));
        const meta = `<meta http-equiv="Content-Security-Policy" content="${buildCsp({ apiOrigin, scriptHashes: hashes })}" />`;
        return html.replace(/(<meta charset="[^"]*"\s*\/?>)/i, `$1\n    ${meta}`);
      },
    },
  };
}

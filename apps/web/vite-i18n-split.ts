import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dictChunkFiles, preloadScript, type BundleChunk } from "./src/i18n/dictPreload";

// Serves each language block of src/i18n/translations.ts as its own virtual
// module, so the app can download only the active language. translations.ts
// stays the single source file (and the full table for tests); this plugin only
// slices it at the top-level "  ar: {" / "  en: {" blocks.
const SOURCE = fileURLToPath(new URL("./src/i18n/translations.ts", import.meta.url));
const IDS: Record<string, "ar" | "en"> = { "virtual:i18n-ar": "ar", "virtual:i18n-en": "en" };

export function sliceLanguageBlock(source: string, lang: "ar" | "en"): string {
  const lines = source.split("\n");
  const start = lines.findIndex((l) => l === `  ${lang}: {`);
  if (start < 0) throw new Error(`i18n-split: block for ${lang} not found`);
  const end = lines.findIndex((l, i) => i > start && l === "  },");
  if (end < 0) throw new Error(`i18n-split: end of ${lang} block not found`);
  return `export default {\n${lines.slice(start + 1, end).join("\n")}\n};\n`;
}

export function i18nSplit() {
  return {
    name: "i18n-split",
    transformIndexHtml: {
      order: "post" as const,
      handler(_html: string, ctx: { bundle?: Record<string, BundleChunk> }) {
        if (!ctx.bundle) return []; // dev server: nothing hashed to preload
        const files = dictChunkFiles(ctx.bundle);
        if (!files.ar && !files.en) return [];
        return [{ tag: "script", children: preloadScript(files), injectTo: "head-prepend" as const }];
      },
    },
    resolveId(id: string) {
      return id in IDS ? `\0${id}` : null;
    },
    load(this: { addWatchFile?: (f: string) => void }, id: string) {
      if (!id.startsWith("\0") || !(id.slice(1) in IDS)) return null;
      this.addWatchFile?.(SOURCE);
      return sliceLanguageBlock(readFileSync(SOURCE, "utf8"), IDS[id.slice(1)]);
    },
  };
}

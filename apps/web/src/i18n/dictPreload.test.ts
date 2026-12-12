import { describe, expect, it } from "vitest";
import { dictChunkFiles, preloadScript } from "./dictPreload";

describe("dictionary preload from index.html", () => {
  it("maps the virtual chunks to hashed file names", () => {
    const files = dictChunkFiles({
      a: { fileName: "assets/_virtual_i18n-ar-AAA.js", facadeModuleId: "\0virtual:i18n-ar" },
      b: { fileName: "assets/_virtual_i18n-en-BBB.js", facadeModuleId: "\0virtual:i18n-en" },
      c: { fileName: "assets/index-CCC.js", facadeModuleId: "/src/main.tsx" },
    });
    expect(files).toEqual({ ar: "/assets/_virtual_i18n-ar-AAA.js", en: "/assets/_virtual_i18n-en-BBB.js" });
  });
  it("the snippet preloads only the saved language", () => {
    const run = (saved: string | null) => {
      const links: string[] = [];
      const fakeDoc = { createElement: () => ({} as Record<string, string>), head: { appendChild: (l: Record<string, string>) => links.push(`${l.rel}:${l.href}`) } };
      const fakeLs = { getItem: () => saved };
      new Function("document", "localStorage", preloadScript({ ar: "/a.js", en: "/e.js" }))(fakeDoc, fakeLs);
      return links;
    };
    expect(run(null)).toEqual(["modulepreload:/a.js"]);
    expect(run("en")).toEqual(["modulepreload:/e.js"]);
  });
});

import { describe, expect, it } from "vitest";
import { frameTitle } from "./ErrorScreens";
import { ERROR_SCREEN_COPY } from "./errorScreenCopy";

describe("W31/W32/P32 tab titles on the public screens", () => {
  it("frameTitle uses the screen's own language, not the Arabic index.html title", () => {
    expect(frameTitle(ERROR_SCREEN_COPY.en.w8NotFoundTitle)).toBe("Page not found · Assistant");
    expect(frameTitle(ERROR_SCREEN_COPY.ar.w8NotFoundTitle)).toBe("الصفحة مش موجودة · Assistant");
  });
  it("the sources set document.title in the components", async () => {
    // @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
    const { readFileSync } = await import("node:fs");
    expect(readFileSync("src/wave8/ErrorScreens.tsx", "utf8")).toMatch(/document\.title = frameTitle\(title\)/);
    expect(readFileSync("src/wave8/StatusPage.tsx", "utf8")).toMatch(/document\.title = `\$\{pageTitle\} · Assistant`/);
  });
});

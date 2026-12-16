import { describe, expect, it } from "vitest";

type Mod = { evaluate: (f: { name: string; kb: number }[]) => { problems: string[]; initial: number } };
const load = async (): Promise<Mod> => (await import(/* @vite-ignore */ ["../../scripts", "check-bundle-budget.mjs"].join("/"))) as Mod;

describe("bundle budget checker", () => {
  it("passes a small build", async () => {
    const { evaluate } = await load();
    const r = evaluate([
      { name: "index.html", kb: 1.5 },
      { name: "assets/index-ab.js", kb: 74 },
      { name: "assets/index-ab.css", kb: 9 },
      { name: "assets/_virtual_i18n-ar-xy.js", kb: 15 },
      { name: "assets/Screen-zz.js", kb: 18 },
    ]);
    expect(r.problems).toEqual([]);
  });
  it("flags a heavy entry, css and lazy chunk", async () => {
    const { evaluate } = await load();
    const r = evaluate([
      { name: "assets/index-ab.js", kb: 95 },
      { name: "assets/index-ab.css", kb: 13 },
      { name: "assets/Big-zz.js", kb: 30 },
    ]);
    expect(r.problems.length).toBe(3);
  });
});

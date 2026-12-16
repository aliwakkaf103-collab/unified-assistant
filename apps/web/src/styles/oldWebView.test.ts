// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// NOTE: ".css?raw" imports resolve to EMPTY strings under this vitest config (CSS
// modules are stubbed), which made this guard pass vacuously on zero bytes.
// Read the real files instead, and assert they are non-empty below.
const read = (rel: string) => readFileSync(`src/styles/${rel}`, "utf8");
const global = read("global.css");
const tokens = read("tokens.css");
const wave8 = read("wave8.css");
const waveAr = read("wave-ar-mobile.css");

// Android WebView 83 (Chrome 83) ignores CSS the build does not lower. esbuild lowers inset and inset-inline-*,
// but leaves the shorthands below untouched, so a rule using them silently loses its spacing on old devices.
const css: { f: string; text: string }[] = [
  { f: "global.css", text: global },
  { f: "tokens.css", text: tokens },
  { f: "wave8.css", text: wave8 },
  { f: "wave-ar-mobile.css", text: waveAr },
];

describe("old WebView CSS guard", () => {
  it("actually reads non-empty CSS (a stubbed import must fail here, not pass vacuously)", () => {
    for (const { f, text } of css) {
      expect(text.length, `${f} read as empty`).toBeGreaterThan(100);
    }
  });

  it("does not use padding-inline, margin-inline or padding-block shorthands (Chrome 87+)", () => {
    const bad: string[] = [];
    for (const { f, text } of css) {
      text.split("\n").forEach((line: string, i: number) => {
        if (/(^|[;{\s])(padding-inline|margin-inline|padding-block|margin-block)\s*:/.test(line)) bad.push(`${f}:${i + 1}`);
      });
    }
    expect(bad).toEqual([]);
  });

  it("pairs every 100dvh with a 100vh fallback on the line before", () => {
    const bad: string[] = [];
    for (const { f, text } of css) {
      const lines = text.split("\n");
      lines.forEach((line: string, i: number) => {
        if (/dvh/.test(line) && !/vh/.test((lines[i - 1] || "").replace(/dvh/g, ""))) bad.push(`${f}:${i + 1}`);
      });
    }
    expect(bad).toEqual([]);
  });

  it("does not use one-sided inset-inline-start/end (esbuild lowers them to a :not(:-webkit-any(:lang(..))) rule that Chrome 83 drops, so LTR loses the offset)", () => {
    const bad: string[] = [];
    for (const { f, text } of css) {
      text.split("\n").forEach((line: string, i: number) => {
        if (/inset-inline-(start|end)\s*:/.test(line.replace(/\/\*.*?\*\//g, ""))) bad.push(`${f}:${i + 1}`);
      });
    }
    expect(bad).toEqual([]);
  });
});

import { describe, expect, it } from "vitest";
import { TRANSLATIONS } from "./translations";

const ar = TRANSLATIONS.ar as Record<string, string>;
const en = TRANSLATIONS.en as Record<string, string>;
const ph = (s: string) => (s.match(/\{\w+\}/g) || []).sort().join(",");

describe("translations parity (ar vs en)", () => {
  it("has the same keys in both languages", () => {
    expect(Object.keys(ar).filter((k) => !(k in en))).toEqual([]);
    expect(Object.keys(en).filter((k) => !(k in ar))).toEqual([]);
  });
  it("has no empty values", () => {
    for (const [k, v] of Object.entries({ ...ar })) expect(v.trim(), `ar ${k}`).not.toBe("");
    for (const [k, v] of Object.entries({ ...en })) expect(v.trim(), `en ${k}`).not.toBe("");
  });
  it("uses the same {placeholders} in both languages", () => {
    for (const k of Object.keys(ar)) expect(ph(ar[k]), `placeholders of ${k}`).toBe(ph(en[k] ?? ""));
  });
  it("has no Eastern Arabic digits in ar values", () => {
    for (const [k, v] of Object.entries(ar)) expect(v, `ar ${k}`).not.toMatch(/[\u0660-\u0669\u06F0-\u06F9]/);
  });
  it("has the voice button labels added in 6218b53d", () => {
    for (const k of ["voicePlayLabel", "voicePauseLabel"]) {
      expect(ar[k]).toBeTruthy();
      expect(en[k]).toBeTruthy();
    }
  });
});

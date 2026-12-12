import { describe, expect, it } from "vitest";
import { guardedSubmit, parseBoundedAmount } from "./guard";

function fakeEvent() {
  const attrs = new Map<string, string>();
  let prevented = 0;
  const form = { setAttribute: (k: string, v: string) => attrs.set(k, v), removeAttribute: (k: string) => attrs.delete(k) };
  return { e: { currentTarget: form, preventDefault: () => { prevented += 1; } } as never, attrs, prevented: () => prevented };
}

describe("guardedSubmit", () => {
  it("ignores a second submit while the first is running, then allows again", async () => {
    let calls = 0;
    let release: () => void = () => {};
    const gate = new Promise<void>((r) => { release = r; });
    const h = guardedSubmit("t:1", async () => { calls += 1; await gate; });
    const a = fakeEvent();
    const first = h(a.e);
    expect(a.attrs.get("data-busy")).toBe("true");
    const b = fakeEvent();
    await h(b.e);
    expect(calls).toBe(1);
    expect(b.prevented()).toBe(1);
    release();
    await first;
    expect(a.attrs.has("data-busy")).toBe(false);
    await h(fakeEvent().e);
    expect(calls).toBe(2);
  });
  it("releases the lock when the handler throws", async () => {
    const h = guardedSubmit("t:2", async () => { throw new Error("x"); });
    await expect(h(fakeEvent().e)).rejects.toThrow();
    let ran = false;
    await guardedSubmit("t:2", async () => { ran = true; })(fakeEvent().e);
    expect(ran).toBe(true);
  });
});

describe("parseBoundedAmount", () => {
  it("accepts in-range numbers and rejects junk", () => {
    expect(parseBoundedAmount("10", 100)).toBe(10);
    expect(parseBoundedAmount("0", 100)).toBe(0);
    for (const bad of ["", " ", "abc", "-1", "101", "Infinity", "NaN"]) expect(parseBoundedAmount(bad, 100)).toBeNull();
  });
  it("rejects non-decimal numeric syntax that Number() would accept", () => {
    for (const bad of ["0x10", "1e3", "0b101", "1_000", ".5", "5."]) expect(parseBoundedAmount(bad, 10000)).toBeNull();
    expect(parseBoundedAmount("2.50", 100)).toBe(2.5);
  });
});

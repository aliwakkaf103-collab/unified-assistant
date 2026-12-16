import { afterEach, describe, expect, it, vi } from "vitest";
import { safeGet, safeRemove, safeSet } from "../../src/safeStorage";
import { beginGoogleNonce, takeGoogleNonce } from "../../src/screens/googleNonce";

function memoryStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
  };
}
function useStorage(ls: unknown) {
  vi.stubGlobal("window", { localStorage: ls });
  vi.stubGlobal("localStorage", ls);
}
function blocked() {
  const boom = () => {
    throw new Error("SecurityError");
  };
  const win = {};
  Object.defineProperty(win, "localStorage", { get: boom });
  vi.stubGlobal("window", win);
  vi.stubGlobal("localStorage", { getItem: boom, setItem: boom, removeItem: boom });
}

afterEach(() => vi.unstubAllGlobals());

describe("batch 10: storage that throws never crashes", () => {
  it("works normally when storage is available", () => {
    useStorage(memoryStorage());
    expect(safeSet("k", "v")).toBe(true);
    expect(safeGet("k")).toBe("v");
    safeRemove("k");
    expect(safeGet("k")).toBeNull();
  });
  it("reads give null and writes report false when access throws", () => {
    blocked();
    expect(safeGet("k")).toBeNull();
    expect(safeSet("k", "v")).toBe(false);
    expect(() => safeRemove("k")).not.toThrow();
  });
  it("a full quota is reported, not thrown", () => {
    useStorage({ ...memoryStorage(), setItem: () => { throw new Error("QuotaExceededError"); } });
    expect(safeSet("k", "v")).toBe(false);
  });
  it("the Google nonce flow survives blocked storage", async () => {
    blocked();
    await expect(beginGoogleNonce()).resolves.toMatch(/^[0-9a-f]{64}$/);
    expect(takeGoogleNonce()).toBeNull();
  });
  it("the Google nonce round trip still works", async () => {
    useStorage(memoryStorage());
    await beginGoogleNonce(1000);
    expect(takeGoogleNonce(2000)).toMatch(/^[0-9a-f]{64}$/);
    expect(takeGoogleNonce(2000)).toBeNull();
  });
});

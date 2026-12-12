import { describe, expect, it, vi } from "vitest";
import { newIdempotencyKey } from "./client";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe("newIdempotencyKey", () => {
  it("returns a v4 uuid when crypto.randomUUID is missing (old Android WebView)", () => {
    const real = globalThis.crypto;
    vi.stubGlobal("crypto", { getRandomValues: real.getRandomValues.bind(real) });
    try {
      const a = newIdempotencyKey();
      expect(a).toMatch(UUID);
      expect(newIdempotencyKey()).not.toBe(a);
    } finally {
      vi.unstubAllGlobals();
    }
  });
  it("still works with no crypto at all", () => {
    vi.stubGlobal("crypto", undefined);
    try { expect(newIdempotencyKey()).toMatch(UUID); } finally { vi.unstubAllGlobals(); }
  });
  it("uses the native one when present", () => {
    expect(newIdempotencyKey()).toMatch(UUID);
  });
});

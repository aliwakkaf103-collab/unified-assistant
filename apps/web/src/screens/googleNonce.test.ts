import { beforeEach, describe, expect, it } from "vitest";
import { beginGoogleNonce, sha256Hex, takeGoogleNonce } from "./googleNonce";

const store = new Map<string, string>();
(globalThis as unknown as { localStorage: Storage }).localStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => void store.set(k, v),
  removeItem: (k: string) => void store.delete(k),
} as Storage;

beforeEach(() => store.clear());

describe("google sign-in browser nonce", () => {
  it("sha256Hex matches the known vector", async () => {
    expect(await sha256Hex("abc")).toBe("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  });

  it("begin stores a nonce and returns its 64-hex challenge; take returns it once", async () => {
    const cn = await beginGoogleNonce(1000);
    expect(cn).toMatch(/^[0-9a-f]{64}$/);
    const nonce = takeGoogleNonce(2000);
    expect(nonce).toMatch(/^[0-9a-f]{64}$/);
    expect(await sha256Hex(nonce as string)).toBe(cn);
    expect(takeGoogleNonce(2001)).toBeNull();
  });

  it("expires after 10 minutes and ignores corrupt storage", async () => {
    await beginGoogleNonce(0);
    expect(takeGoogleNonce(10 * 60 * 1000 + 1)).toBeNull();
    store.set("a30_google_nonce", "{not json");
    expect(takeGoogleNonce(1)).toBeNull();
  });

  it("each sign-in gets a fresh nonce", async () => {
    const a = await beginGoogleNonce(1);
    const b = await beginGoogleNonce(2);
    expect(a).not.toBe(b);
  });
});

describe("android app detection", () => {
  it("adds app=1 only for the A30 Android WebView user agent", async () => {
    const { googleStartPath, isAndroidApp } = await import("./googleNonce");
    const cn = "a".repeat(64);
    expect(isAndroidApp("Mozilla/5.0 (Linux; Android 9) Chrome/83 A30AndroidApp/2.1.0")).toBe(true);
    expect(isAndroidApp("Mozilla/5.0 Chrome/120")).toBe(false);
    expect(googleStartPath(cn, "x A30AndroidApp/2.1.0")).toBe(`/auth/google/start?cn=${cn}&app=1`);
    expect(googleStartPath(cn, "Mozilla/5.0")).toBe(`/auth/google/start?cn=${cn}`);
  });
});

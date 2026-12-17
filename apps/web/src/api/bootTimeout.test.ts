// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { BOOT_ME_TIMEOUT_MS, bootTimeoutSignal, isAbortError } from "./bootTimeout";
import appSource from "../App.tsx?raw";

describe("boot /me timeout", () => {
  afterEach(() => vi.useRealTimers());
  it("aborts after the cap and not before", () => {
    vi.useFakeTimers();
    const { signal } = bootTimeoutSignal();
    vi.advanceTimersByTime(BOOT_ME_TIMEOUT_MS - 1);
    expect(signal.aborted).toBe(false);
    vi.advanceTimersByTime(2);
    expect(signal.aborted).toBe(true);
  });
  it("clear() cancels the abort", () => {
    vi.useFakeTimers();
    const { signal, clear } = bootTimeoutSignal();
    clear();
    vi.advanceTimersByTime(BOOT_ME_TIMEOUT_MS * 2);
    expect(signal.aborted).toBe(false);
  });
  it("cap is about 30s and abort errors are recognised", () => {
    expect(BOOT_ME_TIMEOUT_MS).toBe(30000);
    expect(isAbortError(new DOMException("x", "AbortError"))).toBe(true);
    expect(isAbortError(new Error("x"))).toBe(false);
  });
  it("caps only initial and restored identity checks, never ordinary data requests", () => {
    expect(appSource.match(/bootTimeoutSignal\(\)/g)?.length).toBe(2);
    expect(appSource).toContain('("/me", { signal: boot.signal })');
    expect(appSource).toContain('("/me", { signal: timeout.signal }, false)');
    expect(appSource).toContain("isAbortError(err)");
    expect(appSource).toContain("timeout.clear()");
  });
});

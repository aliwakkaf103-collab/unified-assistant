import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { probeWithShellDeadline } from "../../src/api/bootShell";

afterEach(() => vi.useRealTimers());

describe("login shell does not wait for a cold API (perf)", () => {
  it("slow probe: shell callback fires at the deadline, result still returned", async () => {
    vi.useFakeTimers();
    const onShell = vi.fn();
    const p = probeWithShellDeadline(() => new Promise<string>((r) => setTimeout(() => r("late"), 40000)), onShell, 1200);
    await vi.advanceTimersByTimeAsync(1199);
    expect(onShell).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(onShell).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(40000);
    await expect(p).resolves.toBe("late");
  });
  it("fast probe: shell callback never fires", async () => {
    vi.useFakeTimers();
    const onShell = vi.fn();
    await expect(probeWithShellDeadline(async () => "ok", onShell, 1200)).resolves.toBe("ok");
    await vi.advanceTimersByTimeAsync(5000);
    expect(onShell).not.toHaveBeenCalled();
  });
  it("probe rejection still clears the timer", async () => {
    vi.useFakeTimers();
    const onShell = vi.fn();
    await expect(probeWithShellDeadline(async () => { throw new Error("x"); }, onShell, 1200)).rejects.toThrow("x");
    await vi.advanceTimersByTimeAsync(5000);
    expect(onShell).not.toHaveBeenCalled();
  });
  it("App uses it only on the no-hint branch", () => {
    const src = readFileSync("src/App.tsx", "utf8");
    expect(src).toContain("probeWithShellDeadline(");
    expect(src.indexOf("if (!hasSessionHint())")).toBeLessThan(src.indexOf("probeWithShellDeadline("));
  });
});

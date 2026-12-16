import { afterEach, describe, expect, it, vi } from "vitest";
import { prefersReducedMotion, scrollBehavior } from "../../src/motion";

function stubMatchMedia(matches: boolean) {
  vi.stubGlobal("window", { matchMedia: (q: string) => ({ matches: matches && q.includes("prefers-reduced-motion: reduce") }) });
}

afterEach(() => vi.unstubAllGlobals());

describe("reduced motion", () => {
  it("is smooth when the user has no preference", () => {
    stubMatchMedia(false);
    expect(prefersReducedMotion()).toBe(false);
    expect(scrollBehavior()).toBe("smooth");
  });
  it("is instant when the user prefers reduced motion", () => {
    stubMatchMedia(true);
    expect(prefersReducedMotion()).toBe(true);
    expect(scrollBehavior()).toBe("auto");
  });
  it("is smooth when matchMedia is unavailable", () => {
    vi.stubGlobal("window", {});
    expect(scrollBehavior()).toBe("smooth");
  });
});

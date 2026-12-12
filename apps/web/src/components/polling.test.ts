import { afterEach, describe, expect, it, vi } from "vitest";
import { whenVisible } from "./polling";

afterEach(() => vi.unstubAllGlobals());

describe("whenVisible", () => {
  it("runs the callback when the tab is visible", () => {
    vi.stubGlobal("document", { visibilityState: "visible" });
    const fn = vi.fn();
    whenVisible(fn)();
    expect(fn).toHaveBeenCalledTimes(1);
  });
  it("skips the callback while the tab is hidden", () => {
    vi.stubGlobal("document", { visibilityState: "hidden" });
    const fn = vi.fn();
    whenVisible(fn)();
    expect(fn).not.toHaveBeenCalled();
  });
  it("runs when there is no document (non-browser)", () => {
    vi.stubGlobal("document", undefined);
    const fn = vi.fn();
    whenVisible(fn)();
    expect(fn).toHaveBeenCalledTimes(1);
  });
});

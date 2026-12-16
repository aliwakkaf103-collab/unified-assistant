// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { applyViewportHeight, SHORT_VIEWPORT_PX } from "./viewportHeight";

function fakeWin(innerHeight: number, vvHeight?: number): Window {
  return { innerHeight, visualViewport: vvHeight === undefined ? null : { height: vvHeight } } as unknown as Window;
}

describe("applyViewportHeight", () => {
  it("publishes --app-h and --vh from the real visible height", () => {
    expect(applyViewportHeight(document, fakeWin(751))).toBe(751);
    expect(document.documentElement.style.getPropertyValue("--app-h")).toBe("751px");
    expect(document.documentElement.style.getPropertyValue("--vh")).toBe("7.51px");
    expect(document.documentElement.classList.contains("vh-short")).toBe(false);
  });
  it("prefers visualViewport and flags short viewports", () => {
    applyViewportHeight(document, fakeWin(751, SHORT_VIEWPORT_PX - 100));
    expect(document.documentElement.classList.contains("vh-short")).toBe(true);
  });
  it("ignores a zero height", () => {
    applyViewportHeight(document, fakeWin(751));
    expect(applyViewportHeight(document, fakeWin(0))).toBe(0);
    expect(document.documentElement.style.getPropertyValue("--app-h")).toBe("751px");
  });
});

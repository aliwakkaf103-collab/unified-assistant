import { describe, expect, it } from "vitest";
import { scrolledUpMoreThanScreen, scrollTopAfterPrepend } from "./chatScroll";

describe("chatScroll", () => {
  it("scrolledUpMoreThanScreen is true only beyond one viewport from the bottom", () => {
    // 1000 tall thread, 200 tall viewport: bottom means scrollTop 800.
    expect(scrolledUpMoreThanScreen(1000, 800, 200)).toBe(false); // at the bottom
    expect(scrolledUpMoreThanScreen(1000, 600, 200)).toBe(false); // exactly one screen up
    expect(scrolledUpMoreThanScreen(1000, 599, 200)).toBe(true); // more than one screen up
    expect(scrolledUpMoreThanScreen(0, 0, 0)).toBe(false); // empty thread never reports
  });

  it("scrollTopAfterPrepend keeps the same message in view after older messages land", () => {
    const prev = { firstId: "m10", scrollHeight: 1000, scrollTop: 300 };
    // 500px of older messages were prepended above m10.
    expect(scrollTopAfterPrepend(prev, ["m5", "m6", "m10", "m11"], 1500)).toBe(800);
  });

  it("returns null when this was not a prepend", () => {
    const prev = { firstId: "m10", scrollHeight: 1000, scrollTop: 300 };
    expect(scrollTopAfterPrepend(prev, ["m10", "m11"], 1200)).toBeNull(); // same first message: appended
    expect(scrollTopAfterPrepend(prev, ["m20", "m21"], 400)).toBeNull(); // m10 gone: a different page
    expect(scrollTopAfterPrepend(prev, [], 1000)).toBeNull();
    expect(scrollTopAfterPrepend(null, ["m1"], 500)).toBeNull();
    expect(scrollTopAfterPrepend({ firstId: null, scrollHeight: 0, scrollTop: 0 }, ["m1"], 100)).toBeNull();
  });
});

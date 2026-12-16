import { describe, expect, it } from "vitest";
import { scrollTopAfterPrepend, scrolledUpMoreThanScreen } from "../../src/screens/chatScroll";

describe("W20 chat scroll helpers", () => {
  it("pill threshold is one viewport", () => {
    expect(scrolledUpMoreThanScreen(3000, 2000, 600)).toBe(false); // 400px above bottom
    expect(scrolledUpMoreThanScreen(3000, 1000, 600)).toBe(true); // 1400px above bottom
    expect(scrolledUpMoreThanScreen(3000, 2400, 600)).toBe(false); // at bottom
  });
  it("prepending older messages keeps the visible message in place", () => {
    const prev = { firstId: "m10", scrollHeight: 2000, scrollTop: 40 };
    const next = scrollTopAfterPrepend(prev, ["m8", "m9", "m10", "m11"], 2600);
    expect(next).toBe(640);
  });
  it("is not a prepend when the first message is unchanged, replaced, or there is no snapshot", () => {
    const prev = { firstId: "m10", scrollHeight: 2000, scrollTop: 40 };
    expect(scrollTopAfterPrepend(prev, ["m10", "m11", "m12"], 2300)).toBeNull();
    expect(scrollTopAfterPrepend(prev, ["x1", "x2"], 900)).toBeNull();
    expect(scrollTopAfterPrepend(null, ["m1"], 100)).toBeNull();
    expect(scrollTopAfterPrepend(prev, [], 0)).toBeNull();
  });
});

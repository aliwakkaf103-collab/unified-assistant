import { describe, expect, it } from "vitest";
import { nextTrapTarget } from "./focus";

const mk = (n: number) => Array.from({ length: n }, (_, i) => ({ id: i }) as unknown as HTMLElement);

describe("nextTrapTarget", () => {
  it("wraps forward from last to first and backward from first to last", () => {
    const items = mk(3);
    expect(nextTrapTarget(items, items[2], false)).toBe(items[0]);
    expect(nextTrapTarget(items, items[0], true)).toBe(items[2]);
  });
  it("lets the browser move focus inside the range", () => {
    const items = mk(3);
    expect(nextTrapTarget(items, items[1], false)).toBeNull();
    expect(nextTrapTarget(items, items[1], true)).toBeNull();
  });
  it("pulls focus in when it is outside the container, and handles empty", () => {
    const items = mk(2);
    expect(nextTrapTarget(items, null, false)).toBe(items[0]);
    expect(nextTrapTarget(items, null, true)).toBe(items[1]);
    expect(nextTrapTarget([], null, false)).toBeNull();
  });
});

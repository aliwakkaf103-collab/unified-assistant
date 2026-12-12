import { describe, expect, it } from "vitest";
import { QA_NOTIFICATIONS, qaItems, qaMode } from "./qaPreview";

describe("qaPreview", () => {
  it("only recognises the two documented modes", () => {
    expect(qaMode("?qa=empty")).toBe("empty");
    expect(qaMode("?qa=notifs")).toBe("notifs");
    expect(qaMode("?qa=other")).toBeNull();
    expect(qaMode("")).toBeNull();
  });
  it("leaves real data untouched with no mode", () => {
    const real = [{ id: "1" }];
    expect(qaItems("usage", real, null)).toBe(real);
  });
  it("empty mode blanks only the listed kinds", () => {
    const real = [{ id: "1" }];
    expect(qaItems("usage", real, "empty")).toEqual([]);
    expect(qaItems("audits", real, "empty")).toEqual([]);
    expect(qaItems("notifications", real, "empty")).toBe(real);
  });
  it("notifs mode prepends samples to notifications only", () => {
    const real = [{ id: "r" }];
    const out = qaItems("notifications", real, "notifs");
    expect(out.length).toBe(QA_NOTIFICATIONS.length + 1);
    expect(qaItems("usage", real, "notifs")).toBe(real);
  });
});

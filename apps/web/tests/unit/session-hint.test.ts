// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { clearSessionHint, hasSessionHint } from "../../src/api/client";

afterEach(() => {
  clearSessionHint();
});

describe("hasSessionHint boot gate", () => {
  it("is false on a fresh browser (no hint cookie)", () => {
    expect(hasSessionHint()).toBe(false);
  });

  it("is true when the API set the hint cookie (cookie-based session)", () => {
    document.cookie = "a30_session_hint=1; Path=/";
    expect(hasSessionHint()).toBe(true);
  });

  it("ignores leftover token keys in localStorage (cookie-only session)", () => {
    localStorage.setItem("a30_access_token", "stale");
    expect(hasSessionHint()).toBe(false);
    localStorage.removeItem("a30_access_token");
  });

  it("clearSessionHint drops the cookie", () => {
    document.cookie = "a30_session_hint=1; Path=/";
    clearSessionHint();
    expect(hasSessionHint()).toBe(false);
  });
});

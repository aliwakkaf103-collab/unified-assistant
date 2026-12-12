import { describe, expect, it } from "vitest";
import { slugWithFallback, toWorkspaceSlug } from "./workspaceSlug";

describe("workspace slug", () => {
  it("latin names become a slug", () => {
    expect(toWorkspaceSlug("My Shop 2")).toBe("my-shop-2");
    expect(slugWithFallback("", "My Shop")).toBe("my-shop");
  });
  it("Arabic-only name gets a workspace-NNNN fallback", () => {
    expect(slugWithFallback("", "شركة الأمل", () => 0)).toBe("workspace-1000");
    expect(slugWithFallback("", "شركة الأمل", () => 0.999999)).toBe("workspace-9999");
  });
  it("typed slug wins over the name", () => {
    expect(slugWithFallback("acme", "شركة")).toBe("acme");
  });
  it("one-character result also falls back", () => {
    expect(slugWithFallback("", "x", () => 0.5)).toMatch(/^workspace-\d{4}$/);
  });
});

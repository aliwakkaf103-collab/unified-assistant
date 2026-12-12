import { describe, expect, it } from "vitest";
import { errorCopyFor } from "./errorCopy";

// Codes the API can return that need their own copy (a status fallback would be misleading).
const CODES = ["UPSTREAM_UNAVAILABLE", "PLAN_BUDGET_EXCEEDED", "TENANT_BUDGET_EXCEEDED", "QUOTA_EXCEEDED", "CHILD_CAP_REACHED", "PLAN_NOT_PENDING"];

describe("error copy coverage", () => {
  it("has distinct AR and EN text for specific codes", () => {
    const generic = errorCopyFor("NO_SUCH_CODE", 409, "en");
    for (const c of CODES) {
      expect(errorCopyFor(c, 409, "en")).not.toBe(generic);
      expect(errorCopyFor(c, 409, "ar").length).toBeGreaterThan(5);
    }
  });
});

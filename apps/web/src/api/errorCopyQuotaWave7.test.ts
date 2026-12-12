import { describe, expect, it } from "vitest";
import { ERROR_COPY_BY_CODE, errorCopyFor } from "./errorCopy";

// Wave 7: S34's 503 + Retry-After must surface as assistant-specific copy,
// not the generic 503 "service unavailable" line.
describe("LLM_QUOTA_EXHAUSTED copy (wave 7)", () => {
  it("maps the code to assistant-specific text in both languages", () => {
    expect(errorCopyFor("LLM_QUOTA_EXHAUSTED", 503, "en")).toBe(ERROR_COPY_BY_CODE.LLM_QUOTA_EXHAUSTED.en);
    expect(errorCopyFor("LLM_QUOTA_EXHAUSTED", 503, "ar")).toBe(ERROR_COPY_BY_CODE.LLM_QUOTA_EXHAUSTED.ar);
    expect(ERROR_COPY_BY_CODE.LLM_QUOTA_EXHAUSTED.en.toLowerCase()).toContain("assistant");
    expect(ERROR_COPY_BY_CODE.LLM_QUOTA_EXHAUSTED.ar.length).toBeGreaterThan(5);
  });

  it("prefers the code copy over the generic 503 status copy", () => {
    expect(errorCopyFor("LLM_QUOTA_EXHAUSTED", 503, "en")).not.toBe(errorCopyFor("NO_SUCH_CODE", 503, "en"));
  });
});

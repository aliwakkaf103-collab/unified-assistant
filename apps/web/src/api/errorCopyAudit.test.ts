import { describe, expect, it } from "vitest";
import { errorCopyFor, ERROR_COPY_BY_CODE } from "./errorCopy";

describe("b7 error copy audit", () => {
  it("wrong current password (403 INVALID_CREDENTIALS) is not shown as 'not allowed'", () => {
    const ar = errorCopyFor("INVALID_CREDENTIALS", 403, "ar");
    expect(ar).toContain("كلمة المرور");
    expect(errorCopyFor("INVALID_CREDENTIALS", 403, "en")).toMatch(/password/i);
  });
  it("timeouts and media type have their own line", () => {
    for (const c of ["REQUEST_TIMEOUT", "UPSTREAM_TIMEOUT", "UNSUPPORTED_MEDIA_TYPE", "METHOD_NOT_ALLOWED"]) {
      expect(ERROR_COPY_BY_CODE[c]).toBeTruthy();
    }
    expect(errorCopyFor("HTTP_ERROR", 408, "ar")).toMatch(/[\u0600-\u06FF]/);
  });
  it("every row has Arabic text with no Latin letters and a different English line", () => {
    for (const [code, row] of Object.entries(ERROR_COPY_BY_CODE)) {
      expect(row.ar, code).toMatch(/[\u0600-\u06FF]/);
      expect(row.ar.replace(/Google/g, ""), code).not.toMatch(/[A-Za-z]{4,}/);
      expect(row.ar).not.toBe(row.en);
    }
  });
});

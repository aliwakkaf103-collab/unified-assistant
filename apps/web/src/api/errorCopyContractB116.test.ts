// @vitest-environment node
// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { ERROR_COPY_BY_CODE } from "./errorCopy";

// B116: packages/contracts/api-error-codes.json is the single shared list of
// every error.code the API can emit; the API side
// (tests/unit/test_error_codes_contract_b116.py) fails when the API starts
// emitting an unlisted code. This side fails when a listed code has no Arabic
// copy, so a new API code can never fall through to a raw English status line.
// Path is relative to the vitest cwd (apps/web), matching cspReportOnly.test.ts.
const API_CODES: string[] = JSON.parse(readFileSync("../../packages/contracts/api-error-codes.json", "utf8"));

describe("B116 error-copy contract", () => {
  it("the shared contract list is non-empty", () => {
    expect(API_CODES.length).toBeGreaterThanOrEqual(30);
  });

  it("every API error code has its own Arabic copy", () => {
    for (const code of API_CODES) {
      const row = ERROR_COPY_BY_CODE[code];
      expect(row, `${code}: no row in ERROR_COPY_BY_CODE`).toBeTruthy();
      expect(row.ar, `${code}: ar must be Arabic text`).toMatch(/[\u0600-\u06FF]/);
      expect(row.ar, `${code}: ar must differ from en`).not.toBe(row.en);
      expect(row.en.length, `${code}: en must be non-empty`).toBeGreaterThan(5);
    }
  });
});

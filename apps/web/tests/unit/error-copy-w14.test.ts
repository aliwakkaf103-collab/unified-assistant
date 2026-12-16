import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../src/api/client";
import { ERROR_COPY_BY_CODE, ERROR_COPY_BY_STATUS, errorCopyFor } from "../../src/api/errorCopy";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stub(lang: "ar" | "en", status: number, body: unknown) {
  const store = new Map([["ai_pref_lang", lang]]);
  vi.stubGlobal("document", { cookie: "" });
  vi.stubGlobal("window", {
    localStorage: {
      getItem: (k: string) => (store.has(k) ? store.get(k)! : null),
      setItem: () => undefined,
      removeItem: () => undefined,
    },
  });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })));
}

describe("W14 error code to localized copy", () => {
  it("every code and status row has Arabic and English text", () => {
    for (const row of [...Object.values(ERROR_COPY_BY_CODE), ...Object.values(ERROR_COPY_BY_STATUS)]) {
      expect(row.ar).toMatch(/[\u0600-\u06FF]/);
      expect(row.en).toMatch(/^[\x20-\x7E]+$/);
    }
  });

  it("maps a known code to English copy, not the raw server message", async () => {
    stub("en", 409, { error: { code: "CONFLICT", message: "duplicate key value violates constraint pk_x" } });
    const err = await apiFetch("/x").catch((e) => e);
    expect(err.message).toBe(ERROR_COPY_BY_CODE.CONFLICT.en);
    expect(err.message).not.toContain("duplicate key");
  });

  it("unknown code in English falls back to status copy, then generic, never raw text", async () => {
    stub("en", 418, { error: { code: "TEAPOT_X", message: "internal stack detail" } });
    const err = await apiFetch("/x").catch((e) => e);
    expect(err.message).not.toContain("internal");
    expect(err.message).toBe(errorCopyFor("TEAPOT_X", 418, "en"));
  });

  it("unknown code in Arabic with English text falls back to Arabic copy", async () => {
    stub("ar", 418, { error: { code: "TEAPOT_X", message: "internal stack detail" } });
    const err = await apiFetch("/x").catch((e) => e);
    expect(err.message).toMatch(/[\u0600-\u06FF]/);
    expect(err.message).not.toContain("internal");
  });
});

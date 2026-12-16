import { describe, expect, it } from "vitest";
import { statusLabel } from "./statusLabel";
import { TRANSLATIONS } from "./translations";

const API_STATUSES = ["active", "suspended", "deleted", "disabled", "invited", "revoked", "archived", "draft", "approved", "deprecated",
  "candidate", "superseded", "rejected", "pending", "expired", "detected", "triaged", "investigating", "contained", "resolved", "closed",
  "pending_approval", "executed", "queued", "delivered", "done", "failed", "offline", "processing", "indexed", "running", "completed", "denied", "cancelled", "blocked"];

describe("statusLabel covers every status the API can store", () => {
  for (const lang of ["ar", "en"] as const) {
    it(lang, () => {
      const t = (k: keyof typeof TRANSLATIONS.ar) => TRANSLATIONS[lang][k];
      for (const s of API_STATUSES) {
        const label = statusLabel(t as never, s);
        expect(label, s).not.toBe(s);
        if (lang === "ar") expect(label, s).toMatch(/[\u0600-\u06FF]/);
      }
    });
  }
  it("unknown values still pass through", () => {
    expect(statusLabel(((k: string) => k) as never, "weird_state")).toBe("weird_state");
  });
});

import { describe, expect, it } from "vitest";
import { projectFormError } from "./projectForm";
import { TRANSLATIONS } from "../i18n/translations";

describe("projectFormError", () => {
  it("rejects blank or whitespace-only names", () => {
    expect(projectFormError("")).toBe("projectNameRequired");
    expect(projectFormError("   ", "ok-key")).toBe("projectNameRequired");
  });
  it("accepts a name for the edit form (no key)", () => {
    expect(projectFormError(" Alpha ")).toBeNull();
  });
  it("validates the key on create, case-insensitively", () => {
    expect(projectFormError("Alpha", "A")).toBe("projectKeyInvalid");
    expect(projectFormError("Alpha", "bad key")).toBe("projectKeyInvalid");
    expect(projectFormError("Alpha", "Alpha_1")).toBeNull();
  });
  it("has both localized messages", () => {
    for (const lang of ["ar", "en"] as const) {
      expect(TRANSLATIONS[lang].projectNameRequired).toBeTruthy();
    }
  });
});

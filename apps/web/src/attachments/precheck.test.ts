import { describe, expect, it } from "vitest";
import { MAX_DOC_BYTES, precheckFile } from "./attachmentsApi";
import { TRANSLATIONS } from "../i18n/translations";

describe("precheckFile", () => {
  it("rejects empty files", () => {
    expect(precheckFile({ size: 0 }, "document")).toBe("empty");
    expect(precheckFile({ size: 0 }, "image")).toBe("empty");
  });
  it("rejects documents over the 20 MB cap but allows exactly the cap", () => {
    expect(precheckFile({ size: MAX_DOC_BYTES + 1 }, "document")).toBe("tooLarge");
    expect(precheckFile({ size: MAX_DOC_BYTES }, "document")).toBeNull();
  });
  it("does not size-reject images (they are downscaled before upload)", () => {
    expect(precheckFile({ size: 50 * 1024 * 1024 }, "image")).toBeNull();
  });
  it("has the new message in both languages", () => {
    expect(TRANSLATIONS.ar.attachmentEmpty).toBeTruthy();
    expect(TRANSLATIONS.en.attachmentEmpty).toBeTruthy();
  });
});

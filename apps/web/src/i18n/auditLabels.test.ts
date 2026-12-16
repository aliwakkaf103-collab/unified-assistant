import { describe, expect, it } from "vitest";
import { auditActionLabel, auditOutcomeLabel, auditResourceLabel, shortId, toolDescLabel, toolNameLabel } from "./auditLabels";

describe("auditLabels", () => {
  it("labels known actions in both languages and falls back to the raw key", () => {
    expect(auditActionLabel("ar", "auth.session.created")).toBe("تسجيل دخول");
    expect(auditActionLabel("en", "auth.session.created")).toBe("Signed in");
    expect(auditActionLabel("ar", "some.unknown_action")).toBe("some.unknown_action");
    expect(auditActionLabel("en", null)).toBe("");
  });
  it("resource labels match case-insensitively", () => {
    expect(auditResourceLabel("ar", "Memory_Item")).toBe("ذاكرة");
    expect(auditResourceLabel("en", "unknown_thing")).toBe("unknown_thing");
  });
  it("outcome labels tolerate backend casing variants", () => {
    expect(auditOutcomeLabel("ar", "SUCCESS")).toBe("نجاح");
    expect(auditOutcomeLabel("en", "Failed")).toBe("Failure");
    expect(auditOutcomeLabel("en", "denied")).toBe("Denied");
  });
  it("shortId shortens uuids only", () => {
    expect(shortId("f251b514-1234-5678-9abc-def012345678")).toBe("f251b514");
    expect(shortId("not-a-uuid")).toBe("not-a-uuid");
    expect(shortId(null)).toBe("");
  });
  it("tool labels fall back to the raw name and description", () => {
    expect(toolNameLabel("ar", "calculator")).toBe("الحاسبة");
    expect(toolNameLabel("en", "mystery_tool")).toBe("mystery_tool");
    expect(toolDescLabel("ar", "mystery_tool", "raw desc")).toBe("raw desc");
  });
  it("Arabic labels carry no Latin letters (Google stays as a brand)", () => {
    const known = ["auth.session.created", "budget.updated", "conversation.autotitled", "integrations.google_callback.exchange_failed"];
    for (const key of known) {
      const ar = auditActionLabel("ar", key).replace(/Google/g, "");
      expect(ar).not.toMatch(/[A-Za-z]/);
    }
  });
});

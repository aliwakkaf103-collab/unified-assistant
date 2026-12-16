import { describe, expect, it } from "vitest";
import { TRANSLATIONS } from "../i18n/translations";
import { documentSearchPath } from "./SubscriberDocumentsList";

describe("documents tag filter", () => {
  it("documentSearchPath builds q and tag params", () => {
    expect(documentSearchPath("", "")).toBe("/document-search?limit=100");
    expect(documentSearchPath(" inv ", "finance")).toBe("/document-search?q=inv&tag=finance&limit=100");
    expect(documentSearchPath("a&b", "")).toContain("q=a%26b");
  });
  it("new keys exist in Arabic and English", () => {
    for (const k of ["docsSearchLabel", "docsTagFilter", "docsAllTags", "docsNoMatch", "subDocsColTags", "docsEditTags"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

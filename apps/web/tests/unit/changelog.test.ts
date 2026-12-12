import { describe, expect, it } from "vitest";
import { CHANGELOG, latestChangelogSummary, sortedChangelog } from "../../src/subscriber/changelog";
import { changelogTitle } from "../../src/subscriber/SubscriberChangelog";

describe("changelog", () => {
  it("has bilingual, non-empty entries with unique ids and ISO dates", () => {
    expect(CHANGELOG.length).toBeGreaterThan(0);
    const ids = new Set(CHANGELOG.map((e) => e.id));
    expect(ids.size).toBe(CHANGELOG.length);
    for (const e of CHANGELOG) {
      expect(e.date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(e.title.ar.trim()).not.toBe("");
      expect(e.title.en.trim()).not.toBe("");
      expect(e.items.length).toBeGreaterThan(0);
      for (const it of e.items) {
        expect(it.ar.trim()).not.toBe("");
        expect(it.en.trim()).not.toBe("");
      }
    }
  });
  it("sorts newest first without mutating the source", () => {
    const a = { id: "a", date: "2026-01-01", title: { ar: "أ", en: "a" }, items: [] };
    const b = { id: "b", date: "2026-02-01", title: { ar: "ب", en: "b" }, items: [] };
    const src = [a, b];
    expect(sortedChangelog(src).map((e) => e.id)).toEqual(["b", "a"]);
    expect(src[0].id).toBe("a");
  });
  it("summarises the latest release per language", () => {
    expect(latestChangelogSummary("en", [])).toBe("");
    expect(latestChangelogSummary("en")).toContain(sortedChangelog()[0].title.en);
    expect(latestChangelogSummary("ar")).toContain(sortedChangelog()[0].title.ar);
    expect(changelogTitle("ar")).not.toBe(changelogTitle("en"));
  });
});

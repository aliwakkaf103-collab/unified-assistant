import { describe, expect, it } from "vitest";
import source from "./ConversationsScreen.tsx?raw";

// a11y backfill: the conversation-list search input has keyboard result
// navigation but no visible label, so it must expose an accessible name.
// Placeholder alone is not a label.
describe("ConversationsScreen search inputs (a11y)", () => {
  it("every type=\"search\" input carries an aria-label", () => {
    const tags = source.match(/<input\b[\s\S]*?\/??>(?=<)/g) ?? [];
    const searchInputs = tags.filter((t) => t.includes('type="search"'));
    expect(searchInputs.length).toBeGreaterThanOrEqual(2);
    for (const tag of searchInputs) {
      expect(tag).toContain("aria-label=");
    }
  });

  it("rename inputs keep their accessible names", () => {
    const renameLabels = source.match(/aria-label=\{t\("renameConv"\)\}/g) ?? [];
    expect(renameLabels.length).toBeGreaterThanOrEqual(2);
  });
});

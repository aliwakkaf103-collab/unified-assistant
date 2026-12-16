import { describe, expect, it } from "vitest";
import { isHelpKey, SHORTCUTS, SHORTCUT_TEXT } from "./ShortcutHelp";

describe("isHelpKey", () => {
  it("opens on a bare ? outside inputs", () => {
    expect(isHelpKey({ key: "?", target: { tagName: "DIV" } })).toBe(true);
  });
  it("ignores other keys, modifiers and IME composition", () => {
    expect(isHelpKey({ key: "/" })).toBe(false);
    expect(isHelpKey({ key: "?", ctrlKey: true })).toBe(false);
    expect(isHelpKey({ key: "?", metaKey: true })).toBe(false);
    expect(isHelpKey({ key: "?", isComposing: true })).toBe(false);
  });
  it("never fires while typing", () => {
    for (const tagName of ["INPUT", "textarea", "SELECT"]) expect(isHelpKey({ key: "?", target: { tagName } })).toBe(false);
    expect(isHelpKey({ key: "?", target: { tagName: "DIV", isContentEditable: true } })).toBe(false);
  });
});

describe("shortcut copy", () => {
  it("has Arabic and English text for every row", () => {
    for (const s of SHORTCUTS) {
      expect(s.label.en.length).toBeGreaterThan(0);
      expect(s.label.ar.length).toBeGreaterThan(0);
    }
    expect(SHORTCUT_TEXT.ar.title).not.toBe(SHORTCUT_TEXT.en.title);
  });
});

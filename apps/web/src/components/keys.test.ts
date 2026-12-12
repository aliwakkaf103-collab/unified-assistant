import { describe, expect, it } from "vitest";
import { isEscapeDismiss, isPlainEnterSubmit } from "./keys";

describe("isPlainEnterSubmit", () => {
  it("submits on plain Enter", () => {
    expect(isPlainEnterSubmit({ key: "Enter" })).toBe(true);
  });
  it("does not submit on Shift+Enter or other keys", () => {
    expect(isPlainEnterSubmit({ key: "Enter", shiftKey: true })).toBe(false);
    expect(isPlainEnterSubmit({ key: "a" })).toBe(false);
  });
  it("does not submit while an IME composition is active", () => {
    expect(isPlainEnterSubmit({ key: "Enter", isComposing: true })).toBe(false);
    expect(isPlainEnterSubmit({ key: "Enter", nativeEvent: { isComposing: true } })).toBe(false);
    expect(isPlainEnterSubmit({ key: "Enter", keyCode: 229 })).toBe(false);
  });
});

describe("isEscapeDismiss", () => {
  it("dismisses on a plain Escape and ignores other keys", () => {
    expect(isEscapeDismiss({ key: "Escape" })).toBe(true);
    expect(isEscapeDismiss({ key: "Enter" })).toBe(false);
  });
  it("ignores Escape pressed during IME composition", () => {
    expect(isEscapeDismiss({ key: "Escape", isComposing: true })).toBe(false);
    expect(isEscapeDismiss({ key: "Escape", nativeEvent: { isComposing: true } })).toBe(false);
    expect(isEscapeDismiss({ key: "Escape", keyCode: 229 })).toBe(false);
  });
});

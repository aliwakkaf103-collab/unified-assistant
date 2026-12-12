import { describe, expect, it } from "vitest";
import { findMarks } from "./searchMarks";

describe("findMarks", () => {
  it("matches case-insensitively and returns original offsets", () => {
    expect(findMarks("Hello hello", "HELLO")).toEqual([[0, 5], [6, 11]]);
  });
  it("returns nothing for an empty query or no match", () => {
    expect(findMarks("abc", "")).toEqual([]);
    expect(findMarks("abc", "z")).toEqual([]);
    expect(findMarks("abc", "\u064E")).toEqual([]);
  });
  it("treats alef variants as the same letter", () => {
    expect(findMarks("قال أحمد", "احمد")).toEqual([[4, 8]]);
    expect(findMarks("قال احمد", "أحمد")).toEqual([[4, 8]]);
  });
  it("ignores diacritics in the text and includes them in the highlight", () => {
    const text = "مَرْحَبًا بك";
    const marks = findMarks(text, "مرحبا");
    expect(marks).toEqual([[0, 9]]);
    expect(text.slice(marks[0][0], marks[0][1])).toBe("مَرْحَبًا");
  });
  it("matches ya/alef-maqsura, ta-marbuta/ha and Eastern digits", () => {
    expect(findMarks("على", "علي")).toEqual([[0, 3]]);
    expect(findMarks("مدرسة", "مدرسه")).toEqual([[0, 5]]);
    expect(findMarks("الغرفة ١٢", "12")).toEqual([[7, 9]]);
  });
  it("caps the number of marks at 100", () => {
    expect(findMarks("a".repeat(500), "a").length).toBe(100);
  });
});

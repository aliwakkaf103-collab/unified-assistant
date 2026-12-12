import { describe, expect, it } from "vitest";
import { classifyFile, resolveDocMime } from "./attachmentsApi";

const f = (name: string, type: string) => ({ name, type }) as File;

describe("classifyFile", () => {
  it("accepts known document and image types", () => {
    expect(classifyFile(f("a.pdf", "application/pdf"))).toBe("document");
    expect(classifyFile(f("a.png", "image/png"))).toBe("image");
  });
  it("falls back to the extension when the browser reports an empty or generic type", () => {
    expect(classifyFile(f("notes.md", ""))).toBe("document");
    expect(classifyFile(f("data.CSV", "application/vnd.ms-excel"))).toBe("document");
    expect(classifyFile(f("brief.docx", ""))).toBe("document");
  });
  it("still rejects unsupported files", () => {
    expect(classifyFile(f("a.exe", "application/x-msdownload"))).toBe("unsupported");
    expect(classifyFile(f("noext", ""))).toBe("unsupported");
    expect(classifyFile(f("pdf", ""))).toBe("unsupported");
  });
  it("never reclassifies an image type as a document by extension", () => {
    expect(classifyFile(f("scan.pdf", "image/png"))).toBe("image");
    expect(resolveDocMime(f("scan.pdf", "image/png"))).toBeNull();
  });
});

describe("resolveDocMime", () => {
  it("returns the canonical mime for the extension", () => {
    expect(resolveDocMime(f("x.md", ""))).toBe("text/markdown");
    expect(resolveDocMime(f("x.csv", "application/vnd.ms-excel"))).toBe("text/csv");
  });
  it("keeps a known type as is", () => {
    expect(resolveDocMime(f("x.txt", "text/plain"))).toBe("text/plain");
  });
});

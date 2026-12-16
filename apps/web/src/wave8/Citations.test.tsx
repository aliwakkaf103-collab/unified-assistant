import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { CitationItem, type Citation } from "./Citations";

const base: Citation = { n: 2, chunk_id: "c1", document_id: "d1", filename: "plan.pdf", page_number: 4, section_title: "Budget", text: "short text", truncated: false };
const render = (c: Citation) => renderToStaticMarkup(<I18nProvider><CitationItem c={c} /></I18nProvider>);

describe("CitationItem", () => {
  it("shows number, filename, page and section for a short chunk with no toggle", () => {
    const html = render(base);
    expect(html).toContain("[2]");
    expect(html).toContain("plan.pdf");
    expect(html).toContain("Budget");
    expect(html).toContain("short text");
    expect(html).not.toContain("aria-expanded");
  });
  it("cuts a long chunk to a 180 character preview and offers a collapsed toggle", () => {
    const long = "x".repeat(400);
    const html = render({ ...base, text: long });
    expect(html).toContain("x".repeat(180) + "...");
    expect(html).not.toContain("x".repeat(181));
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain('aria-controls="w8-cite-c1"');
  });
  it("omits page and section when absent", () => {
    const html = render({ ...base, page_number: null, section_title: null });
    expect(html).not.toContain("Budget");
    expect(html).not.toContain("muted-text small");
  });
});

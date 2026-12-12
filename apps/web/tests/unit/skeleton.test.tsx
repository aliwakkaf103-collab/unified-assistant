import React from "react";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { SkeletonList } from "../../src/components/ui";
import { I18nProvider } from "../../src/i18n/I18nContext";

describe("W16 SkeletonList", () => {
  it("renders the requested rows, busy and labelled, rows hidden from AT", () => {
    const html = renderToStaticMarkup(<I18nProvider><SkeletonList rows={3} /></I18nProvider>);
    expect(html.match(/class="skeleton-row"/g)?.length).toBe(3);
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-label="');
    expect(html).toContain('aria-hidden="true"');
  });
  it("css disables the shimmer under prefers-reduced-motion and sits before the W09 block", () => {
    const css = readFileSync("src/styles/global.css", "utf8");
    const w16 = css.indexOf("/* W16:");
    const w09 = css.indexOf("/* W09:");
    expect(w16).toBeGreaterThan(0);
    expect(w16).toBeLessThan(w09);
    const block = css.slice(w16, w09);
    expect(block).toMatch(/prefers-reduced-motion: reduce\)[\s\S]*animation: none/);
  });
});

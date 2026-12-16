import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { MiniBarChart } from "./ui";

describe("MiniBarChart accessibility", () => {
  it("exposes each bar as an image with label and value", () => {
    const html = renderToStaticMarkup(<MiniBarChart items={[{ label: "Done", value: 3 }, { label: "Failed", value: 1 }]} />);
    expect(html).toContain('role="img"');
    expect(html).toContain('aria-label="Done: 3"');
    expect(html).toContain('aria-label="Failed: 1"');
  });
  it("uses the localized value formatter in the accessible name", () => {
    const html = renderToStaticMarkup(<MiniBarChart items={[{ label: "منجزة", value: 12 }]} formatValue={() => "12"} />);
    expect(html).toContain('aria-label="منجزة: 12"');
  });
});

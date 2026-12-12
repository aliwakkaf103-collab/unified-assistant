// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { nextNavIndex } from "../../src/components/keys";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { SidebarNav } from "../../src/components/chrome";

describe("nextNavIndex (sidebar arrow keys)", () => {
  it("ArrowDown/ArrowUp move and wrap", () => {
    expect(nextNavIndex({ key: "ArrowDown" }, 0, 4)).toBe(1);
    expect(nextNavIndex({ key: "ArrowDown" }, 3, 4)).toBe(0);
    expect(nextNavIndex({ key: "ArrowUp" }, 0, 4)).toBe(3);
    expect(nextNavIndex({ key: "ArrowUp" }, 2, 4)).toBe(1);
  });
  it("Home/End jump to the ends", () => {
    expect(nextNavIndex({ key: "Home" }, 2, 4)).toBe(0);
    expect(nextNavIndex({ key: "End" }, 1, 4)).toBe(3);
  });
  it("leaves Tab, letters and modified keys alone", () => {
    expect(nextNavIndex({ key: "Tab" }, 1, 4)).toBeNull();
    expect(nextNavIndex({ key: "a" }, 1, 4)).toBeNull();
    expect(nextNavIndex({ key: "ArrowDown", altKey: true }, 1, 4)).toBeNull();
    expect(nextNavIndex({ key: "ArrowDown", ctrlKey: true }, 1, 4)).toBeNull();
  });
  it("handles focus outside the list and empty lists", () => {
    expect(nextNavIndex({ key: "ArrowDown" }, -1, 4)).toBe(0);
    expect(nextNavIndex({ key: "ArrowUp" }, -1, 4)).toBe(3);
    expect(nextNavIndex({ key: "ArrowDown" }, 0, 0)).toBeNull();
  });
});

describe("sidebar markup keeps Tab order native", () => {
  it("nav items are plain buttons with no negative tabindex", () => {
    const html = renderToStaticMarkup(
      <I18nProvider>
        <SidebarNav screen="dashboard" onSelect={() => undefined} open={false} onClose={() => undefined} />
      </I18nProvider>,
    );
    expect(html).toContain("nav-item");
    expect(html).not.toContain('tabindex="-1"');
    expect(html).toContain('aria-current="page"');
  });
});

describe("table keyboard behaviour is documented", () => {
  it("docs describe sidebar arrows and table Tab behaviour", () => {
    const doc = readFileSync(resolve(__dirname, "../../../../docs/KEYBOARD_NAVIGATION.md"), "utf8");
    expect(doc).toMatch(/ArrowDown/);
    expect(doc).toMatch(/Tab/);
    expect(doc).toMatch(/table/i);
  });
});

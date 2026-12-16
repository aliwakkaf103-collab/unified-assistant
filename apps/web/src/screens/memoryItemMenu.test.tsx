import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { MemoryItemMenu, MemoryScreen } from "./KnowledgeAndGovernanceScreens";

describe("MemoryItemMenu (phone feedback: per-memory actions in a three-dots menu)", () => {
  it("renders one trigger labelled with the memory actions string", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><MemoryItemMenu items={[{ key: "pin", label: "تثبيت", onSelect: () => {} }]} /></I18nProvider>,
    );
    expect(html).toContain('class="mem-more-wrap"');
    expect(html).toContain(`aria-label="${TRANSLATIONS.ar.memoryItemActions}"`);
    expect(html).toContain('aria-haspopup="menu"');
    expect(html).not.toContain("mem-more-menu"); // closed by default
  });

  it("renders nothing when there are no items", () => {
    const html = renderToStaticMarkup(<I18nProvider><MemoryItemMenu items={[]} /></I18nProvider>);
    expect(html).toBe("");
  });
});

describe("MemoryScreen item actions", () => {
  function render(memories: Record<string, unknown>[]) {
    return renderToStaticMarkup(
      <I18nProvider><MemoryScreen projectId="p1" memories={memories} loading={false} onReload={async () => {}} /></I18nProvider>,
    );
  }

  it("keeps pin/expiry/edit/history/delete inside the overflow menu, not as loose buttons", () => {
    const html = render([{ id: "m1", subject: "s", content: "c", status: "active", category: "fact" }]);
    expect(html).toContain('class="mem-more-wrap"');
    // The loose row is gone: pin/expiry/edit labels appear only inside menu items,
    // which are not rendered while the menu is closed.
    expect(html).not.toContain(`>${TRANSLATIONS.ar.memoryPin}<`);
    expect(html).not.toContain(`>${TRANSLATIONS.ar.memoryExpiryButton}<`);
    expect(html).not.toContain(`>${TRANSLATIONS.ar.memoryEdit}<`);
    expect(html).not.toContain(`>${TRANSLATIONS.ar.memoryHistory}<`);
  });

  it("keeps approve/reject inline for candidates", () => {
    const html = render([{ id: "m1", subject: "s", content: "c", status: "candidate", category: "fact" }]);
    expect(html).toContain(`>${TRANSLATIONS.ar.approve}<`);
    expect(html).toContain(`>${TRANSLATIONS.ar.reject}<`);
    expect(html).toContain('class="mem-more-wrap"');
  });
});

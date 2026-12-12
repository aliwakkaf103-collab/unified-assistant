import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { EmptyState } from "../../src/components/ui";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("W15 EmptyState", () => {
  it("renders title, hint and a next-action button when given", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><EmptyState message="Nothing here" hint="Try this" actionLabel="Do it" onAction={() => {}} /></I18nProvider>,
    );
    expect(html).toContain('role="status"');
    expect(html).toContain("Nothing here");
    expect(html).toContain("Try this");
    expect(html).toContain("Do it");
  });
  it("renders no button when there is no action", () => {
    const html = renderToStaticMarkup(<I18nProvider><EmptyState message="Empty" /></I18nProvider>);
    expect(html).not.toContain("<button");
  });
  it("every empty-state string exists in Arabic and English, none empty", () => {
    for (const k of ["noConversations", "emptyTasks", "emptyMemory", "emptyDocuments", "noPendingApprovals", "emptyNotifications", "contactsEmpty", "skillsEmpty", "skillsEmptyHint"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

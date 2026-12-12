import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { ContactList, contactsSearchPath } from "./SubscriberContactsPanel";
import { parseTagInput } from "./tags";

describe("contacts tags UI helpers", () => {
  it("parseTagInput splits on Latin and Arabic commas, trims and de-duplicates", () => {
    expect(parseTagInput(" VIP, family،vip ,, عميل ")).toEqual(["VIP", "family", "عميل"]);
    expect(parseTagInput("   ")).toEqual([]);
  });
  it("contactsSearchPath builds q and tag params", () => {
    expect(contactsSearchPath("", "")).toBe("/contacts/search?limit=200");
    expect(contactsSearchPath(" ali ", "vip")).toBe("/contacts/search?q=ali&tag=vip&limit=200");
    expect(contactsSearchPath("a&b", "")).toContain("q=a%26b");
  });
  it("ContactList shows tags, empty state, and an edit button named by contact", () => {
    const html = renderToStaticMarkup(
      <I18nProvider>
        <ContactList contacts={[{ id: "1", name: "Layla", email: "l@x.test", tags: ["vip"] }, { id: "2", name: "Omar", tags: [] }]} editingId={null} onEdit={() => {}} onSaveTags={async () => {}} />
      </I18nProvider>,
    );
    expect(html).toContain("vip");
    expect(html).toContain(TRANSLATIONS.ar.contactsNoTags);
    expect(html).toContain(`${TRANSLATIONS.ar.contactsEditTags}: Layla`);
    const empty = renderToStaticMarkup(<I18nProvider><ContactList contacts={[]} editingId={null} onEdit={() => {}} onSaveTags={async () => {}} /></I18nProvider>);
    expect(empty).toContain(TRANSLATIONS.ar.contactsEmpty);
  });
  it("every new key exists in Arabic and English", () => {
    for (const k of ["subContactsTitle", "contactsSearchLabel", "contactsTagFilter", "contactsAllTags", "contactsEmpty", "contactsEditTags", "contactsSaveTags", "tagsCancel"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

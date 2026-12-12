import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { NOTIF_TYPE_LABEL_KEYS, NotificationPrefsPanel } from "./SubscriberNotificationsCenter";

const prefs = [
  { type: "task", enabled: false },
  { type: "gmail_token_maintenance", enabled: true },
];

describe("NotificationPrefsPanel", () => {
  it("renders one labelled checkbox per type with the stored state", () => {
    const html = renderToStaticMarkup(<I18nProvider><NotificationPrefsPanel initial={prefs} /></I18nProvider>);
    expect(html.match(/type="checkbox"/g)?.length).toBe(2);
    expect(html).toContain(TRANSLATIONS.ar.notifPrefsTypeTask);
    expect(html.match(/checked=""/g)?.length).toBe(1);
  });
  it("has Arabic and English labels for every known type", () => {
    for (const key of Object.values(NOTIF_TYPE_LABEL_KEYS)) {
      expect(TRANSLATIONS.ar[key]).toBeTruthy();
      expect(TRANSLATIONS.en[key]).toBeTruthy();
    }
    expect(TRANSLATIONS.ar.notifPrefsTitle).toBeTruthy();
    expect(TRANSLATIONS.en.notifPrefsTitle).toBeTruthy();
  });
});

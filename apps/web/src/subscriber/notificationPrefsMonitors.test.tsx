import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { NOTIF_TYPE_LABEL_KEYS, NotificationPrefsPanel } from "./SubscriberNotificationsCenter";

describe("monitor notification types in preferences", () => {
  it("maps both monitor types to ar and en labels", () => {
    for (const type of ["monitor_stuck_tasks", "monitor_site_down", "monitor_backup"]) {
      const key = NOTIF_TYPE_LABEL_KEYS[type];
      expect(key).toBeTruthy();
      expect(TRANSLATIONS.ar[key]).toBeTruthy();
      expect(TRANSLATIONS.en[key]).toBeTruthy();
    }
  });
  it("renders a checkbox with its label for each monitor type", () => {
    const prefs = [{ type: "monitor_stuck_tasks", enabled: true }, { type: "monitor_site_down", enabled: false }];
    const html = renderToStaticMarkup(<I18nProvider><NotificationPrefsPanel initial={prefs} /></I18nProvider>);
    expect(html.match(/type="checkbox"/g)?.length).toBe(2);
    expect(html).toContain(TRANSLATIONS.ar.notifPrefsTypeStuck);
    expect(html).toContain(TRANSLATIONS.ar.notifPrefsTypeSiteDown);
  });
});

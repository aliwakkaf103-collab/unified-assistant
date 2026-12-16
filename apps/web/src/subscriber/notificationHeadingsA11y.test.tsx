import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { NotificationRelevancePanel } from "./NotificationRelevancePanel";
import { QuietHoursPanel } from "./QuietHoursPanel";
import { NotificationPrefsPanel } from "./SubscriberNotificationsCenter";

const wrap = (el: React.ReactElement) => renderToStaticMarkup(<I18nProvider>{el}</I18nProvider>);

describe("notification panel titles are real headings for screen readers", () => {
  it("prefs, quiet hours and relevance titles carry role=heading level 3", () => {
    const prefs = wrap(<NotificationPrefsPanel initial={[{ type: "task", enabled: true }]} />);
    const relevance = wrap(<NotificationRelevancePanel initial={[]} />);
    expect(prefs).toMatch(new RegExp(`role="heading" aria-level="3"[^>]*>${TRANSLATIONS.ar.notifPrefsTitle}`));
    expect(relevance).toMatch(new RegExp(`role="heading" aria-level="3"[^>]*>${TRANSLATIONS.ar.relevanceTitle}`));
  });
  it("quiet hours renders a level 3 heading too", () => {
    const quiet = wrap(<QuietHoursPanel />);
    expect(quiet).toContain('role="heading" aria-level="3"');
  });
});

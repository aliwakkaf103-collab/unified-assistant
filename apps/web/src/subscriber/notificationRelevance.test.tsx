import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { NotificationRelevancePanel } from "./NotificationRelevancePanel";

const render = (initial: Parameters<typeof NotificationRelevancePanel>[0] extends infer P ? (P extends { initial?: infer I } ? I : never) : never) =>
  renderToStaticMarkup(<I18nProvider><NotificationRelevancePanel initial={initial} /></I18nProvider>);

describe("notification relevance panel", () => {
  it("shows rate, counts and the advice-only hint, read-only", () => {
    const html = render([{ type: "task", sent: 20, read: 1, ignored: 19, pending: 0, read_rate: 0.05, median_minutes_to_read: 3, suggest_mute: true }]);
    expect(html).toContain("task");
    expect(html).toContain("5%");
    expect(html).toContain(TRANSLATIONS.ar.relevanceMuteHint);
    expect(html).not.toMatch(/<button|<input/);
  });
  it("shows the empty state and no hint when not suggested", () => {
    expect(render([])).toContain(TRANSLATIONS.ar.relevanceEmpty);
    const html = render([{ type: "task", sent: 5, read: 5, ignored: 0, pending: 0, read_rate: 1, median_minutes_to_read: 1, suggest_mute: false }]);
    expect(html).not.toContain(TRANSLATIONS.ar.relevanceMuteHint);
  });
  it("has ar and en copy", () => {
    for (const k of ["relevanceTitle", "relevanceHint", "relevanceEmpty", "relevanceRead", "relevanceIgnored", "relevanceMuteHint"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});

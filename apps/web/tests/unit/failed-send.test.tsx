import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { FailedSendActions } from "../../src/screens/FailedSendActions";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";

describe("W19 FailedSendActions", () => {
  it("shows Retry and Dismiss buttons labelled from the dictionary", () => {
    const html = renderToStaticMarkup(<I18nProvider><FailedSendActions busy={false} onRetry={() => {}} onDismiss={() => {}} /></I18nProvider>);
    expect(html).toContain(TRANSLATIONS.ar.retry);
    expect(html).toContain(TRANSLATIONS.ar.dismissFailed);
    expect(html).not.toContain("disabled");
  });
  it("disables both while a send is in flight so a double tap cannot duplicate", () => {
    const html = renderToStaticMarkup(<I18nProvider><FailedSendActions busy onRetry={() => {}} onDismiss={() => {}} /></I18nProvider>);
    expect(html.match(/disabled/g)?.length).toBe(2);
  });
});

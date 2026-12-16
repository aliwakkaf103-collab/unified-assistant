import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { SubscriberMemoryBrowser } from "../../src/subscriber/SubscriberMemoryBrowser";

describe("SubscriberMemoryBrowser export button", () => {
  it("renders a non-submit export button", () => {
    const html = renderToStaticMarkup(<I18nProvider><SubscriberMemoryBrowser /></I18nProvider>);
    const buttons = html.match(/<button[^>]*>[^<]*<\/button>/g) || [];
    const exportBtn = buttons.find((b) => b.includes('type="button"'));
    expect(exportBtn).toBeTruthy();
  });
});

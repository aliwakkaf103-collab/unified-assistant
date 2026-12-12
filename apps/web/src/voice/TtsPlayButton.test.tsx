// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { TtsPlayButton } from "./TtsPlayButton";

vi.mock("./voiceApi", () => ({
  // Never resolves: the button stays in its loading phase for the assertion.
  synthesizeSpeech: vi.fn(() => new Promise<Blob>(() => {})),
}));

afterEach(() => { cleanup(); });

describe("TtsPlayButton", () => {
  it("renders a visible text label next to the icon and keeps the aria-label", () => {
    const html = renderToStaticMarkup(<I18nProvider><TtsPlayButton text="hi" /></I18nProvider>);
    expect(html).toContain('class="voice-play-label"');
    expect(html).toContain("aria-label=");
    expect(html).toContain('class="voice-play-btn"');
  });
  it("announces the loading phase instead of the idle play label", async () => {
    const { container } = render(<I18nProvider><TtsPlayButton text="hi" autoplay /></I18nProvider>);
    await act(async () => { await Promise.resolve(); });
    const btn = container.querySelector("button")!;
    expect(btn.getAttribute("aria-label")).toBe(TRANSLATIONS.ar.voiceLoading);
    expect(btn.textContent).toContain(TRANSLATIONS.ar.voiceLoading);
    expect(btn.disabled).toBe(true);
  });
});

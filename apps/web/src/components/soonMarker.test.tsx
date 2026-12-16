import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { Soon, SoonTag } from "./Soon";
import { FEATURE_SOON } from "../featureAvailability";
import { TtsPlayButton } from "../voice/TtsPlayButton";

describe("Soon marker (قريبًا: visible but not enterable until the feature works)", () => {
  it("renders the Arabic badge copy", () => {
    const html = renderToStaticMarkup(<I18nProvider><SoonTag /></I18nProvider>);
    expect(html).toContain(TRANSLATIONS.ar.soonBadge);
    expect(html).toContain('class="soon-badge"');
  });

  it("wrapper is aria-disabled and dims the control", () => {
    const html = renderToStaticMarkup(<I18nProvider><Soon><button type="button">x</button></Soon></I18nProvider>);
    expect(html).toContain('aria-disabled="true"');
    expect(html).toContain("soon-dim");
  });

  it("both locales carry the badge copy", () => {
    expect(TRANSLATIONS.ar.soonBadge).toBe("قريبًا");
    expect(TRANSLATIONS.en.soonBadge).toBe("Soon");
  });

  it("the TTS listen button is active now that TTS is live-probed (flag off)", () => {
    expect(FEATURE_SOON.ttsListen).toBe(false);
    const html = renderToStaticMarkup(<I18nProvider><TtsPlayButton text="مرحبا" soon={FEATURE_SOON.ttsListen} /></I18nProvider>);
    expect(html).not.toContain("disabled");
    expect(html).not.toContain(TRANSLATIONS.ar.soonBadge);
  });

  it("a flagged TTS button is still disabled and badged", () => {
    const html = renderToStaticMarkup(<I18nProvider><TtsPlayButton text="مرحبا" soon={true} /></I18nProvider>);
    expect(html).toContain("disabled");
    expect(html).toContain(TRANSLATIONS.ar.soonBadge);
  });
});

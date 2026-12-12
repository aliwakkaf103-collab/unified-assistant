// @vitest-environment jsdom
import React from "react";
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { WakingHint } from "./WakingHint";

const WAKING_HINT_COPY = { ar: TRANSLATIONS.ar.wakingHint, en: TRANSLATIONS.en.wakingHint };

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

const ui = (active: boolean, delayMs?: number) => <I18nProvider><WakingHint active={active} delayMs={delayMs} /></I18nProvider>;

describe("WakingHint", () => {
  it("is silent at first and shows the waking copy after the delay", () => {
    const { container } = render(ui(true));
    expect(container.textContent).toBe("");
    act(() => { vi.advanceTimersByTime(5900); });
    expect(container.textContent).toBe("");
    act(() => { vi.advanceTimersByTime(200); });
    expect(container.textContent).toBe(WAKING_HINT_COPY.ar);
    expect(container.querySelector('[role="status"]')).not.toBeNull();
  });
  it("never shows when the call finishes quickly, and hides when it ends", () => {
    const { container, rerender } = render(ui(true));
    act(() => { vi.advanceTimersByTime(3000); });
    rerender(ui(false));
    act(() => { vi.advanceTimersByTime(20000); });
    expect(container.textContent).toBe("");
    rerender(ui(true, 1000));
    act(() => { vi.advanceTimersByTime(1100); });
    expect(container.textContent).toBe(WAKING_HINT_COPY.ar);
    rerender(ui(false, 1000));
    expect(container.textContent).toBe("");
  });
  it("has Arabic and English copy that mention a minute", () => {
    expect(WAKING_HINT_COPY.ar).toContain("دقيقة");
    expect(WAKING_HINT_COPY.en).toContain("minute");
  });
});

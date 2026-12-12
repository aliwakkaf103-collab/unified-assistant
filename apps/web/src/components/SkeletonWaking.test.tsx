// @vitest-environment jsdom
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { SkeletonList } from "./ui";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
afterEach(() => vi.useRealTimers());

describe("SkeletonList waking hint", () => {
  it("shows the hint only after 6 s", async () => {
    vi.useFakeTimers();
    const el = document.createElement("div");
    document.body.appendChild(el);
    const root = createRoot(el);
    await act(async () => { root.render(<I18nProvider><SkeletonList /></I18nProvider>); });
    expect(el.querySelector("[data-testid=waking-hint]")).toBeNull();
    expect(el.querySelector(".skeleton-list")).not.toBeNull();
    await act(async () => { vi.advanceTimersByTime(6100); });
    expect(el.querySelector("[data-testid=waking-hint]")).not.toBeNull();
    await act(async () => { root.unmount(); });
  });
});

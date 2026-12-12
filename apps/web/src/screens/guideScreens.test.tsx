// @vitest-environment jsdom
import React from "react";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";

afterEach(() => cleanup());
import { I18nProvider } from "../i18n/I18nContext";
import { GuideScreen, SupportScreen } from "./GuideScreens";

const apiFetch = vi.fn();
vi.mock("../api/client", async (orig) => ({ ...(await orig<Record<string, unknown>>()), apiFetch: (...a: unknown[]) => apiFetch(...a) }));

function wrap(ui: React.ReactElement) {
  return render(<I18nProvider>{ui}</I18nProvider>);
}

describe("GuideScreen", () => {
  it("renders collapsible sections and filters by search", () => {
    const { container } = wrap(<GuideScreen />);
    const before = container.querySelectorAll("details.guide-section").length;
    expect(before).toBe(22);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zzzz-no-match-zzzz" } });
    expect(container.querySelectorAll("details.guide-section").length).toBe(0);
    expect(screen.getByRole("status")).toBeTruthy();
  });
  it("marks soon items with the badge", () => {
    const { container } = wrap(<GuideScreen />);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: " " } });
    expect(container.querySelectorAll(".soon-badge").length).toBeGreaterThan(0);
  });
});

describe("SupportScreen", () => {
  beforeEach(() => apiFetch.mockReset());
  it("shows mailto and wa.me links from the endpoint", async () => {
    apiFetch.mockResolvedValue({ email: "x@example.test", whatsapp: "+1 551 000 1111" });
    wrap(<SupportScreen />);
    await waitFor(() => expect(document.querySelector('a[href="mailto:x@example.test"]')).toBeTruthy());
    expect(document.querySelector('a[href="https://wa.me/15510001111"]')).toBeTruthy();
    expect(apiFetch).toHaveBeenCalledWith("/support-contact");
  });
  it("hides unset rows and says so", async () => {
    apiFetch.mockResolvedValue({ email: null, whatsapp: null });
    wrap(<SupportScreen />);
    await waitFor(() => expect(document.querySelector(".support-empty")).toBeTruthy());
    expect(document.querySelector("a.support-link")).toBeNull();
  });
});

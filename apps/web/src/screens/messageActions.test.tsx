// @vitest-environment jsdom
import React, { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { I18nProvider } from "../i18n/I18nContext";

// Counts how many times a consumer of useI18n renders. MessageActions is the only consumer mounted here.
const counter = vi.hoisted(() => ({ n: 0 }));
vi.mock("../i18n/I18nContext", async (orig) => {
  const actual = await orig<typeof import("../i18n/I18nContext")>();
  return { ...actual, useI18n: () => { counter.n += 1; return actual.useI18n(); } };
});
import { MessageActions } from "./ConversationsScreen";

afterEach(() => { cleanup(); vi.useRealTimers(); });

function Host() {
  const [n, setN] = useState(0);
  const [open, setOpen] = useState(false);
  const onOpenChange = React.useCallback((_id: string, v: boolean) => setOpen(v), []);
  return (
    <>
      <button data-testid="bump" onClick={() => setN(n + 1)}>{n}</button>
      <MessageActions msgId="m1" text="hello" open={open} onOpenChange={onOpenChange} />
    </>
  );
}

describe("B044 MessageActions is memoized", () => {
  it("does not re-render when the parent re-renders with the same props", () => {
    render(<I18nProvider><Host /></I18nProvider>);
    const first = counter.n;
    expect(first).toBeGreaterThan(0);
    fireEvent.click(screen.getByTestId("bump"));
    fireEvent.click(screen.getByTestId("bump"));
    expect(screen.getByTestId("bump").textContent).toBe("2"); // the parent did re-render
    expect(counter.n).toBe(first);
  });
});

describe("B027 copy feedback", () => {
  it("shows the copied note on success, then closes", async () => {
    vi.useFakeTimers();
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } });
    const onOpenChange = vi.fn();
    render(<I18nProvider><MessageActions msgId="m1" text="hello" open onOpenChange={onOpenChange} /></I18nProvider>);
    await act(async () => { fireEvent.click(screen.getAllByRole("menuitem")[0]); });
    expect(screen.getAllByText(/تم النسخ|Copied/).length).toBeGreaterThan(0);
    act(() => { vi.advanceTimersByTime(1300); });
    expect(onOpenChange).toHaveBeenCalledWith("m1", false);
  });
  it("shows a failure note instead of closing silently", async () => {
    vi.useFakeTimers();
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    const onOpenChange = vi.fn();
    render(<I18nProvider><MessageActions msgId="m1" text="hello" open onOpenChange={onOpenChange} /></I18nProvider>);
    await act(async () => { fireEvent.click(screen.getAllByRole("menuitem")[0]); });
    expect(screen.getAllByText(/تعذّر النسخ|Copy failed/).length).toBeGreaterThan(0);
    expect(onOpenChange).not.toHaveBeenCalled();
    act(() => { vi.advanceTimersByTime(1900); });
    expect(onOpenChange).toHaveBeenCalledWith("m1", false);
  });
  it("does not set state after unmount (timer cleared)", async () => {
    vi.useFakeTimers();
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } });
    const onOpenChange = vi.fn();
    const { unmount } = render(<I18nProvider><MessageActions msgId="m1" text="x" open onOpenChange={onOpenChange} /></I18nProvider>);
    await act(async () => { fireEvent.click(screen.getAllByRole("menuitem")[0]); });
    unmount();
    act(() => { vi.advanceTimersByTime(2000); });
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});

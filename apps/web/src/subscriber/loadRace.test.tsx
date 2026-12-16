// @vitest-environment jsdom
import React from "react";
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { SubscriberContactsPanel } from "./SubscriberContactsPanel";

// Controllable apiFetch: each call returns a promise we resolve by hand, so a
// slow first search can be resolved AFTER a fast second one to prove the
// stale response never overwrites the fresh list.
type Deferred = { resolve: (v: unknown) => void; reject: (e: unknown) => void };
const deferreds: Deferred[] = [];
vi.mock("../api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/client")>();
  return {
    ...actual,
    apiFetch: vi.fn(() => new Promise((resolve, reject) => deferreds.push({ resolve, reject }))),
    friendlyError: () => "error",
  };
});

afterEach(() => {
  cleanup();
  deferreds.length = 0;
  vi.useRealTimers();
});

const empty = { items: [] };

describe("SubscriberContactsPanel load race", () => {
  it("an out-of-order stale response never overwrites the latest search", async () => {
    vi.useFakeTimers();
    const { container } = render(<I18nProvider><SubscriberContactsPanel /></I18nProvider>);
    // Mount fires the first load (search + tags).
    await act(async () => { vi.advanceTimersByTime(1); });
    expect(deferreds.length).toBe(2);
    const [firstSearch, firstTags] = deferreds.splice(0, 2);
    await act(async () => {
      firstTags.resolve(empty);
    });
    // Type a query: debounce 250 ms, then a second search fires.
    const input = container.querySelector('input[type="search"]')!;
    fireEvent.change(input, { target: { value: "omar" } });
    await act(async () => { vi.advanceTimersByTime(300); });
    expect(deferreds.length).toBe(2);
    const [secondSearch, secondTags] = deferreds.splice(0, 2);
    // The second (fresh) search resolves first...
    await act(async () => {
      secondTags.resolve(empty);
      secondSearch.resolve({ items: [{ id: "2", name: "Omar", tags: [] }] });
    });
    expect(container.textContent).toContain("Omar");
    // ...then the stale first search resolves with different data: it must be dropped.
    await act(async () => {
      firstSearch.resolve({ items: [{ id: "1", name: "Layla", tags: [] }] });
    });
    expect(container.textContent).toContain("Omar");
    expect(container.textContent).not.toContain("Layla");
  });
});

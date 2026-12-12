// @vitest-environment jsdom
import React from "react";
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { SubscriberMemoryBrowser } from "./SubscriberMemoryBrowser";

// Enter in the search box submits the form even while the button is disabled,
// so two loads can overlap; a stale response must never overwrite the newer one.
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
});

const items = (rows: unknown[]) => ({ items: rows });

describe("SubscriberMemoryBrowser load race", () => {
  it("an out-of-order stale search never overwrites the latest one", async () => {
    const { container } = render(<I18nProvider><SubscriberMemoryBrowser /></I18nProvider>);
    // Initial load on mount.
    await act(async () => { deferreds.splice(0, 1)[0].resolve(items([])); });
    const form = container.querySelector("form")!;
    // Two quick submits (Enter works while the button is disabled).
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(deferreds.length).toBe(2);
    const [first, second] = deferreds.splice(0, 2);
    await act(async () => { second.resolve(items([{ id: "b", subject: "newer", content: "newer row" }])); });
    expect(container.textContent).toContain("newer row");
    await act(async () => { first.resolve(items([{ id: "a", subject: "older", content: "older row" }])); });
    expect(container.textContent).toContain("newer row");
    expect(container.textContent).not.toContain("older row");
  });
});

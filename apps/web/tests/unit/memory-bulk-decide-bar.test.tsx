// @vitest-environment jsdom
import React from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { MemoryBulkDecideBar } from "../../src/screens/MemoryBulkDecideBar";
import { apiFetch } from "../../src/api/client";

vi.mock("../../src/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../src/api/client")>();
  return { ...actual, apiFetch: vi.fn() };
});

const apiFetchMock = vi.mocked(apiFetch);

const CANDIDATES = [
  { id: "m-1", subject: "يعمل في هندسة البرمجيات", status: "candidate" },
  { id: "m-2", subject: "يحب القهوة", status: "candidate" },
  { id: "m-3", subject: "يسكن في دمشق", status: "candidate" },
];

function wrap(ui: React.ReactElement) {
  return <I18nProvider>{ui}</I18nProvider>;
}

function renderBar(candidates = CANDIDATES, onDone = vi.fn(), onError = vi.fn()) {
  return { onDone, onError, ...render(wrap(<MemoryBulkDecideBar candidates={candidates} onDone={onDone} onError={onError} />)) };
}

function selectAllBox(): HTMLInputElement {
  return screen.getAllByRole("checkbox")[0] as HTMLInputElement;
}

function rowBoxes(): HTMLInputElement[] {
  return screen.getAllByRole("checkbox").slice(1) as HTMLInputElement[];
}

beforeEach(() => {
  apiFetchMock.mockReset();
  apiFetchMock.mockResolvedValue({ decided: [], skipped: [] } as never);
});

afterEach(() => {
  cleanup();
});

describe("MemoryBulkDecideBar selection UI (W27)", () => {
  it("renders select-all plus one checkbox per candidate, none selected, actions disabled", () => {
    renderBar();
    const boxes = screen.getAllByRole("checkbox") as HTMLInputElement[];
    expect(boxes).toHaveLength(4);
    expect(boxes.every((b) => !b.checked)).toBe(true);
    expect(selectAllBox().indeterminate).toBe(false);
    const buttons = screen.getAllByRole("button") as HTMLButtonElement[];
    expect(buttons.every((b) => b.disabled)).toBe(true);
  });

  it("row toggle updates the live count, enables actions, and marks select-all indeterminate", () => {
    renderBar();
    act(() => { fireEvent.click(rowBoxes()[1]); });
    expect(rowBoxes()[1].checked).toBe(true);
    expect(selectAllBox().indeterminate).toBe(true);
    expect(selectAllBox().checked).toBe(false);
    expect(screen.getByText(/1$/)).toBeTruthy();
    const buttons = screen.getAllByRole("button") as HTMLButtonElement[];
    expect(buttons.every((b) => !b.disabled)).toBe(true);
  });

  it("select-all selects every row, then clears every row", () => {
    renderBar();
    act(() => { fireEvent.click(selectAllBox()); });
    expect(rowBoxes().every((b) => b.checked)).toBe(true);
    expect(selectAllBox().indeterminate).toBe(false);
    act(() => { fireEvent.click(selectAllBox()); });
    expect(rowBoxes().every((b) => !b.checked)).toBe(true);
  });

  it("approve posts exactly the selected ids with decision active and reports skipped ids as failures", async () => {
    apiFetchMock.mockResolvedValue({ decided: ["m-1"], skipped: [{ id: "m-3", reason: "gone" }] } as never);
    const onDone = vi.fn();
    renderBar(CANDIDATES, onDone);
    act(() => { fireEvent.click(rowBoxes()[0]); });
    act(() => { fireEvent.click(rowBoxes()[2]); });
    await act(async () => { fireEvent.click(screen.getAllByRole("button")[0]); });

    expect(apiFetchMock).toHaveBeenCalledWith("/memory/items/bulk-decide", {
      method: "POST",
      body: JSON.stringify({ ids: ["m-1", "m-3"], decision: "active" }),
    });
    expect(onDone).toHaveBeenCalled();
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(apiFetchMock).toHaveBeenCalledTimes(1);
  });

  it("reject sends decision rejected", async () => {
    renderBar();
    act(() => { fireEvent.click(rowBoxes()[0]); });
    await act(async () => { fireEvent.click(screen.getAllByRole("button")[1]); });
    expect(apiFetchMock).toHaveBeenCalledWith("/memory/items/bulk-decide", {
      method: "POST",
      body: JSON.stringify({ ids: ["m-1"], decision: "rejected" }),
    });
  });

  it("prunes stale selections when the candidate list reloads (count and select-all stay honest)", () => {
    const { rerender } = renderBar();
    act(() => { fireEvent.click(rowBoxes()[0]); });
    act(() => { fireEvent.click(rowBoxes()[2]); });
    // Reload drops m-3: the stale id must vanish from the count, and select-all
    // must not claim everything is selected when only m-1 of [m-1, m-2] is.
    act(() => {
      rerender(wrap(<MemoryBulkDecideBar candidates={CANDIDATES.slice(0, 2)} onDone={vi.fn()} onError={vi.fn()} />));
    });
    expect(screen.getByText(/1$/)).toBeTruthy();
    expect(selectAllBox().checked).toBe(false);
    expect(selectAllBox().indeterminate).toBe(true);
    expect(rowBoxes()[0].checked).toBe(true);
  });

  it("a fully-selected list that reloads to fewer rows keeps select-all checked", () => {
    const { rerender } = renderBar();
    act(() => { fireEvent.click(selectAllBox()); });
    act(() => {
      rerender(wrap(<MemoryBulkDecideBar candidates={CANDIDATES.slice(0, 2)} onDone={vi.fn()} onError={vi.fn()} />));
    });
    expect(selectAllBox().checked).toBe(true);
    expect(selectAllBox().indeterminate).toBe(false);
  });

  it("calls onError with friendly copy when the bulk call fails", async () => {
    apiFetchMock.mockRejectedValue(new TypeError("fetch failed") as never);
    const onError = vi.fn();
    renderBar(CANDIDATES, vi.fn(), onError);
    act(() => { fireEvent.click(rowBoxes()[0]); });
    await act(async () => { fireEvent.click(screen.getAllByRole("button")[0]); });
    expect(onError).toHaveBeenCalledTimes(1);
    expect(typeof onError.mock.calls[0][0]).toBe("string");
  });
});

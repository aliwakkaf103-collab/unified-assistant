// @vitest-environment jsdom
import React from "react";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiFetch = vi.fn();
vi.mock("../../src/api/client", async () => {
  const real = await vi.importActual<typeof import("../../src/api/client")>("../../src/api/client");
  // W29: I18nProvider loads /users/me/preferences on mount; keep that call out of the per-test mock.
  const isPrefs = (a: unknown[]) => String(a[0]).startsWith("/users/me/preferences");
  return { ...real, apiFetch: (...a: unknown[]) => (isPrefs(a) ? Promise.resolve({ pref_lang: null, pref_theme: null, persona_tone: null }) : apiFetch(...a)), friendlyError: () => "ERR" };
});

import { I18nProvider } from "../../src/i18n/I18nContext";
import { TRANSLATIONS } from "../../src/i18n/translations";
import { CommandPalette, filterCommands, isPaletteKey } from "../../src/wave8/CommandPalette";
import { QuickCapture, isCaptureKey, outcomeFromStatus, subjectFromText } from "../../src/wave8/QuickCapture";
import { Onboarding, dismissKey, isDismissed } from "../../src/wave8/Onboarding";
import { ContactsImport, fillResult, reasonKey } from "../../src/wave8/ContactsImport";
import { DocsReindex } from "../../src/wave8/DocsReindex";
import { CitationItem, Citations } from "../../src/wave8/Citations";
import { Wave8Extras } from "../../src/wave8/Wave8";

const wrap = (ui: React.ReactElement) => render(<I18nProvider>{ui}</I18nProvider>);
const T = TRANSLATIONS.ar;

beforeEach(() => { apiFetch.mockReset(); window.localStorage.clear(); });
afterEach(() => cleanup());

describe("P30 command palette", () => {
  it("Ctrl/Cmd+K opens it, except where chat search owns that key; Ctrl+Shift+K works everywhere", () => {
    expect(isPaletteKey({ key: "k", ctrlKey: true }, "tasks")).toBe(true);
    expect(isPaletteKey({ key: "K", metaKey: true }, "dashboard")).toBe(true);
    // Ctrl+K opens the palette on every screen unless a chat search box has focus.
    expect(isPaletteKey({ key: "k", ctrlKey: true }, "conversations")).toBe(true);
    expect(isPaletteKey({ key: "k", ctrlKey: true }, "history")).toBe(true);
    const chatSearch = document.createElement("input");
    chatSearch.setAttribute("data-chat-search", "true");
    expect(isPaletteKey({ key: "k", ctrlKey: true, target: chatSearch }, "conversations")).toBe(false);
    expect(isPaletteKey({ key: "k", ctrlKey: true, shiftKey: true, target: chatSearch }, "conversations")).toBe(true);
    expect(isPaletteKey({ key: "k", ctrlKey: true, shiftKey: true }, "conversations")).toBe(true);
    expect(isPaletteKey({ key: "k" }, "tasks")).toBe(false);
    expect(isPaletteKey({ key: "k", ctrlKey: true, altKey: true }, "tasks")).toBe(false);
    expect(isPaletteKey({ key: "j", ctrlKey: true }, "tasks")).toBe(false);
  });
  it("filters by label, case-insensitively", () => {
    const items = [{ label: "Tasks" }, { label: "Memory" }];
    expect(filterCommands(items, " ta ")).toEqual([{ label: "Tasks" }]);
    expect(filterCommands(items, "")).toHaveLength(2);
    expect(filterCommands(items, "zzz")).toEqual([]);
  });
  it("opens on the shortcut, filters, navigates on Enter and closes", () => {
    const onSelect = vi.fn();
    wrap(<CommandPalette screen="dashboard" onSelect={onSelect} onNewChat={vi.fn()} onRemember={vi.fn()} />);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const box = screen.getByRole("combobox");
    fireEvent.change(box, { target: { value: T.navTasks } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith("tasks");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("Escape closes without choosing; arrows move the selection", () => {
    const onSelect = vi.fn();
    wrap(<CommandPalette screen="tasks" onSelect={onSelect} onNewChat={vi.fn()} onRemember={vi.fn()} />);
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    const box = screen.getByRole("combobox");
    fireEvent.keyDown(box, { key: "ArrowDown" });
    expect(screen.getAllByRole("option")[1].getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(onSelect).not.toHaveBeenCalled();
  });
  it("shows an empty message when nothing matches", () => {
    wrap(<CommandPalette screen="tasks" onSelect={vi.fn()} onNewChat={vi.fn()} onRemember={vi.fn()} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "zzzzqqq" } });
    expect(screen.getByText(T.w8PaletteEmpty)).toBeTruthy();
  });
});

describe("P29 quick capture", () => {
  it("helpers: subject from first line, outcome from status, shortcut", () => {
    expect(subjectFromText("  line one\nline two ")).toBe("line one");
    expect(subjectFromText("x".repeat(100))).toHaveLength(60);
    expect(outcomeFromStatus("active")).toBe("saved");
    expect(outcomeFromStatus("candidate")).toBe("pending");
    expect(outcomeFromStatus("rejected")).toBe("rejected");
    expect(isCaptureKey({ key: "R", altKey: true, shiftKey: true })).toBe(true);
    expect(isCaptureKey({ key: "r", altKey: true })).toBe(false);
    expect(isCaptureKey({ key: "r", altKey: true, shiftKey: true, ctrlKey: true })).toBe(false);
  });
  it("saves one field to /memory/items with the project and a quick_capture source", async () => {
    apiFetch.mockResolvedValue({ status: "candidate" });
    const onSaved = vi.fn();
    wrap(<QuickCapture projectId="p1" open onOpenChange={vi.fn()} onSaved={onSaved} />);
    fireEvent.change(screen.getByLabelText(T.w8CaptureLabel), { target: { value: "I prefer short answers" } });
    fireEvent.click(screen.getByText(T.w8CaptureSave));
    await waitFor(() => expect(apiFetch).toHaveBeenCalled());
    const [path, init] = apiFetch.mock.calls[0];
    expect(path).toBe("/memory/items");
    const body = JSON.parse(init.body);
    expect(body).toMatchObject({ project_id: "p1", subject: "I prefer short answers", content: "I prefer short answers", source: "quick_capture", memory_type: "semantic" });
    await waitFor(() => expect(screen.getByText(T.w8CapturePending)).toBeTruthy());
    expect(onSaved).toHaveBeenCalled();
  });
  it("keeps the text and says so when memory curation rejects it; save is disabled while empty", async () => {
    apiFetch.mockResolvedValue({ status: "rejected" });
    const onSaved = vi.fn();
    wrap(<QuickCapture projectId="" open onOpenChange={vi.fn()} onSaved={onSaved} />);
    const save = screen.getByText(T.w8CaptureSave) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(T.w8CaptureLabel), { target: { value: "ok" } });
    fireEvent.click(save);
    await waitFor(() => expect(screen.getByText(T.w8CaptureRejected)).toBeTruthy());
    expect(JSON.parse(apiFetch.mock.calls[0][1].body).project_id).toBeUndefined();
    expect((screen.getByLabelText(T.w8CaptureLabel) as HTMLTextAreaElement).value).toBe("ok");
    expect(onSaved).not.toHaveBeenCalled();
  });
  it("the floating button asks to open", () => {
    const onOpenChange = vi.fn();
    wrap(<QuickCapture projectId="" open={false} onOpenChange={onOpenChange} onSaved={vi.fn()} />);
    fireEvent.click(screen.getByText(T.w8CaptureButton));
    expect(onOpenChange).toHaveBeenCalledWith(true);
  });
});

describe("P28 onboarding", () => {
  const status = { steps: [{ key: "chat", done: true }, { key: "memory", done: false }, { key: "document", done: false }, { key: "task", done: false }], done: 1, total: 4, complete: false };
  it("shows four steps with progress and opens the right screen", async () => {
    apiFetch.mockResolvedValue(status);
    const onGo = vi.fn();
    wrap(<Onboarding userId="u1" onGo={onGo} />);
    await waitFor(() => expect(screen.getByTestId("onb-progress")).toBeTruthy());
    expect(screen.getByTestId("onb-progress").textContent).toBe(T.w8OnbProgress.replace("{done}", "1").replace("{total}", "4"));
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
    fireEvent.click(screen.getAllByText(T.w8OnbOpen)[0]);
    expect(onGo).toHaveBeenCalledWith("memory");
  });
  it("dismissal is remembered per user and stops the fetch next time", async () => {
    apiFetch.mockResolvedValue(status);
    wrap(<Onboarding userId="u1" onGo={vi.fn()} />);
    await waitFor(() => screen.getByText(T.w8OnbDismiss));
    fireEvent.click(screen.getByText(T.w8OnbDismiss));
    expect(window.localStorage.getItem(dismissKey("u1"))).toBe("1");
    expect(screen.queryByText(T.w8OnbTitle)).toBeNull();
    expect(isDismissed("u1")).toBe(true);
    expect(isDismissed("u2")).toBe(false);
    cleanup();
    apiFetch.mockClear();
    wrap(<Onboarding userId="u1" onGo={vi.fn()} />);
    expect(apiFetch).not.toHaveBeenCalled();
  });
  it("renders nothing if the status call fails", async () => {
    apiFetch.mockRejectedValue(new Error("down"));
    const { container } = wrap(<Onboarding userId="u3" onGo={vi.fn()} />);
    await waitFor(() => expect(apiFetch).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });
});

describe("P21 contacts import", () => {
  it("helpers", () => {
    expect(reasonKey("blank_name")).toBe("w8CiReasonBlankName");
    expect(reasonKey("phone_too_long")).toBe("w8CiReasonTooLong");
    expect(reasonKey("contact_limit")).toBe("w8CiReasonLimit");
    expect(fillResult("{created}/{skipped}/{rejected}", { created: 2, skipped_duplicates: 1, rejected_count: 3 })).toBe("2/1/3");
  });
  it("checks first (dry run), then imports, and lists rejected rows with reasons", async () => {
    apiFetch.mockResolvedValue({ dry_run: true, total_rows: 3, created: 1, skipped_duplicates: 1, rejected: [{ row: 3, reason: "invalid_email" }], rejected_count: 1 });
    const onDone = vi.fn();
    wrap(<ContactsImport onDone={onDone} />);
    fireEvent.change(screen.getByLabelText(T.w8CiPaste), { target: { value: "name,email\nA,a@x.test" } });
    fireEvent.click(screen.getByText(T.w8CiCheck));
    await waitFor(() => expect(screen.getByTestId("ci-result")).toBeTruthy());
    expect(JSON.parse(apiFetch.mock.calls[0][1].body)).toEqual({ csv_text: "name,email\nA,a@x.test", dry_run: true });
    expect(apiFetch.mock.calls[0][0]).toBe("/contacts/import");
    expect(within(screen.getByTestId("ci-result")).getByText(T.w8CiRow.replace("{row}", "3").replace("{reason}", T.w8CiReasonInvalidEmail))).toBeTruthy();
    expect(onDone).not.toHaveBeenCalled();
    apiFetch.mockResolvedValue({ dry_run: false, total_rows: 3, created: 1, skipped_duplicates: 1, rejected: [], rejected_count: 1 });
    fireEvent.click(screen.getByText(T.w8CiImport));
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(JSON.parse(apiFetch.mock.calls[1][1].body).dry_run).toBe(false);
  });
  it("refuses text over 200 KB without calling the API; buttons need text", () => {
    wrap(<ContactsImport />);
    expect((screen.getByText(T.w8CiImport) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(T.w8CiPaste), { target: { value: "x".repeat(200001) } });
    fireEvent.click(screen.getByText(T.w8CiImport));
    expect(apiFetch).not.toHaveBeenCalled();
    expect(screen.getByText(T.w8CiTooBig)).toBeTruthy();
  });
});

describe("P23 re-index", () => {
  const docs = [{ id: "d1", filename: "a.pdf", status: "failed" }, { id: "d2", filename: "b.txt", status: "indexed" }];
  it("posts the re-index for that document, reloads and reports the chunk count", async () => {
    apiFetch.mockResolvedValue({ id: "d1", status: "indexed", progress_pct: 100, chunks_count: 7 });
    const onReload = vi.fn().mockResolvedValue(undefined);
    wrap(<DocsReindex documents={docs} onReload={onReload} />);
    expect(screen.getByText(T.docStatusFailed)).toBeTruthy();
    fireEvent.click(screen.getByLabelText(`${T.w8RiButton}: a.pdf`));
    await waitFor(() => expect(onReload).toHaveBeenCalled());
    expect(apiFetch).toHaveBeenCalledWith("/documents/d1/reindex", { method: "POST" });
    expect(screen.getByText(T.w8RiDone.replace("{n}", "7"), { exact: false })).toBeTruthy();
  });
  it("shows the error and keeps the list on failure; empty state without documents", async () => {
    apiFetch.mockRejectedValue(new Error("x"));
    const { unmount } = wrap(<DocsReindex documents={docs} onReload={vi.fn()} />);
    fireEvent.click(screen.getByLabelText(`${T.w8RiButton}: b.txt`));
    await waitFor(() => expect(screen.getByText("ERR")).toBeTruthy());
    unmount();
    wrap(<DocsReindex documents={[]} onReload={vi.fn()} />);
    expect(screen.getByText(T.w8RiEmpty)).toBeTruthy();
  });
});

describe("P24 citations", () => {
  const long = "word ".repeat(80);
  const c = { n: 1, chunk_id: "c1", document_id: "d1", filename: "plan.pdf", page_number: 4, section_title: "Budget", text: long, truncated: false };
  it("shows file, page and section, and expands to the full chunk", () => {
    wrap(<CitationItem c={c} />);
    expect(screen.getByText("plan.pdf")).toBeTruthy();
    expect(screen.getByText(T.w8CtPage.replace("{n}", "4"), { exact: false })).toBeTruthy();
    expect(screen.getByText("Budget", { exact: false })).toBeTruthy();
    const toggle = screen.getByText(T.w8CtShow);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(toggle);
    expect(screen.getByText(T.w8CtHide).getAttribute("aria-expanded")).toBe("true");
    expect(document.getElementById("w8-cite-c1")!.textContent).toBe(long);
  });
  it("searches /knowledge/citations with the encoded question and handles no results", async () => {
    apiFetch.mockResolvedValue({ items: [] });
    wrap(<Citations projectId="p" />);
    fireEvent.change(screen.getByLabelText(T.w8CtPlaceholder), { target: { value: "what & why?" } });
    fireEvent.click(screen.getByText(T.w8CtSearch));
    await waitFor(() => expect(screen.getByText(T.w8CtNone)).toBeTruthy());
    expect(apiFetch.mock.calls[0][0]).toBe("/knowledge/citations?query=what%20%26%20why%3F");
  });
});

describe("W33 print and per-screen extras", () => {
  it("shows a print button on audit and memory only", () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => undefined);
    // In a regular browser the button is active and calls window.print().
    const realUA = navigator.userAgent;
    Object.defineProperty(navigator, "userAgent", { value: "Mozilla/5.0 (X11; Linux x86_64) Chrome/120.0", configurable: true });
    const { unmount } = wrap(<Wave8Extras screen="audit" projectId="" documents={[]} onReload={vi.fn()} />);
    const btn = screen.getByText(T.w8Print).closest("button")!;
    expect(btn.disabled).toBe(false);
    fireEvent.click(btn);
    expect(print).toHaveBeenCalled();
    unmount();
    // Inside the Android WebView print() is a no-op: disabled with the Soon badge.
    Object.defineProperty(navigator, "userAgent", { value: "Mozilla/5.0 (Linux; Android 13) Chrome/83.0 A30AndroidApp/1.0", configurable: true });
    const r2 = wrap(<Wave8Extras screen="audit" projectId="" documents={[]} onReload={vi.fn()} />);
    const btnApp = screen.getByText(T.w8Print).closest("button")!;
    expect(btnApp.disabled).toBe(true);
    expect(screen.getByText(T.soonBadge)).toBeTruthy();
    r2.unmount();
    Object.defineProperty(navigator, "userAgent", { value: realUA, configurable: true });
    for (const s of ["tasks", "dashboard", "knowledge"] as const) {
      const r = wrap(<Wave8Extras screen={s} projectId="" documents={[]} onReload={vi.fn()} />);
      expect(screen.queryByText(T.w8Print)).toBeNull();
      r.unmount();
    }
    print.mockRestore();
  });
});

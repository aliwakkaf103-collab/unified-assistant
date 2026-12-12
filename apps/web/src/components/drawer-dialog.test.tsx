// @vitest-environment jsdom
import React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { SidebarNav } from "./chrome";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const tree = (open: boolean, onClose = () => undefined) => (
  <I18nProvider><SidebarNav screen="dashboard" onSelect={() => undefined} open={open} onClose={onClose} /></I18nProvider>
);

describe("mobile drawer dialog semantics", () => {
  it("closed (desktop sidebar): no dialog role, no aria-modal", () => {
    const html = renderToStaticMarkup(tree(false));
    expect(html).not.toContain('role="dialog"');
    expect(html).not.toContain("aria-modal");
  });
  it("open (mobile drawer): role=dialog and aria-modal", () => {
    const html = renderToStaticMarkup(tree(true));
    expect(html).toContain('role="dialog"');
    expect(html).toContain('aria-modal="true"');
  });
  it("open: focus moves into drawer, Tab wraps, Escape closes", async () => {
    const onClose = vi.fn();
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => { root.render(tree(true, onClose)); });
    const aside = host.querySelector("aside") as HTMLElement;
    expect(aside.contains(document.activeElement)).toBe(true);
    const items = Array.from(aside.querySelectorAll<HTMLElement>("button"));
    items[items.length - 1].focus();
    const tab = new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true });
    document.dispatchEvent(tab);
    expect(document.activeElement).toBe(items[0]);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    expect(onClose).toHaveBeenCalled();
    await act(async () => { root.unmount(); });
  });
});

describe("drawer vs PWA install banner", () => {
  it("flags the body while the drawer is open and clears it on close", async () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => { root.render(tree(true)); });
    expect(document.body.hasAttribute("data-drawer-open")).toBe(true);
    await act(async () => { root.render(tree(false)); });
    expect(document.body.hasAttribute("data-drawer-open")).toBe(false);
    await act(async () => { root.unmount(); });
    host.remove();
  });
});

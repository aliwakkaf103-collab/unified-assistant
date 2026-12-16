// @vitest-environment jsdom
import React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it, beforeEach } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { SidebarNav } from "./chrome";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const chats = (n: number) => Array.from({ length: n }, (_, i) => ({ id: `c${i}`, title: `chat ${i}` }));

const tree = (allChats = chats(35)) => (
  <I18nProvider>
    <SidebarNav
      screen="conversations"
      onSelect={() => undefined}
      open={false}
      onClose={() => undefined}
      recentChats={allChats.slice(0, 1)}
      allChats={allChats}
      onOpenChat={() => undefined}
      onNewChat={() => undefined}
    />
  </I18nProvider>
);

describe("drawer chat history (B004/B005)", () => {
  let host: HTMLDivElement;
  let root: ReturnType<typeof createRoot>;

  beforeEach(() => {
    window.localStorage.clear();
    host = document.createElement("div");
    document.body.appendChild(host);
    root = createRoot(host);
  });

  it("B005: show-more list lives in a scroll region and renders every chat", async () => {
    await act(async () => { root.render(tree()); });
    const toggle = host.querySelector(".nav-history-toggle") as HTMLButtonElement;
    await act(async () => { toggle.click(); });
    const showMore = Array.from(host.querySelectorAll<HTMLButtonElement>(".nav-recent")).find((b) => b.getAttribute("aria-expanded") !== null)!;
    await act(async () => { showMore.click(); });
    const region = host.querySelector('[data-testid="nav-all-scroll"]');
    expect(region).not.toBeNull();
    expect(region!.querySelectorAll(".nav-all-chat").length).toBe(35);
    await act(async () => { root.unmount(); });
    host.remove();
  });

  it("B004: expanded state persists to localStorage and restores on next mount", async () => {
    await act(async () => { root.render(tree()); });
    expect(host.querySelector('[data-testid="recent-chats"]')).toBeNull();
    const toggle = host.querySelector(".nav-history-toggle") as HTMLButtonElement;
    await act(async () => { toggle.click(); });
    expect(host.querySelector('[data-testid="recent-chats"]')).not.toBeNull();
    expect(window.localStorage.getItem("a30-drawer-history-open")).toBe("1");
    await act(async () => { root.unmount(); });
    host.remove();

    // Next mount (reload): the group starts expanded.
    const host2 = document.createElement("div");
    document.body.appendChild(host2);
    const root2 = createRoot(host2);
    await act(async () => { root2.render(tree()); });
    expect(host2.querySelector('[data-testid="recent-chats"]')).not.toBeNull();
    await act(async () => { root2.unmount(); });
    host2.remove();
  });
});

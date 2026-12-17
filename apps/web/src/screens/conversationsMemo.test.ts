import { describe, expect, it } from "vitest";
import convSrc from "./ConversationsScreen.tsx?raw";
import appSrc from "../App.tsx?raw";
import swSrc from "../pwa/registerServiceWorker.ts?raw";
import { SEARCH_DEBOUNCE_MS, filterMessages, sortPinnedFirst } from "./conversationsMemo";

const pinned = (c: unknown) => !!(c as { pinned?: boolean }).pinned;

describe("B034 search debounce", () => {
  it("is 250 ms and ConversationsScreen uses the constant", () => {
    expect(SEARCH_DEBOUNCE_MS).toBe(250);
    const src = convSrc;
    expect(src).toContain("}, SEARCH_DEBOUNCE_MS);");
    expect(src).not.toMatch(/\}, 400\);\s*\n\s*return \(\) => \{\s*\n\s*alive = false/);
  });
});

describe("B044 memoized helpers", () => {
  it("sortPinnedFirst puts pinned first and keeps order within groups without mutating", () => {
    const rows = [{ id: "a" }, { id: "b", pinned: true }, { id: "c" }, { id: "d", pinned: true }];
    const out = sortPinnedFirst(rows, pinned);
    expect(out.map((r) => r.id)).toEqual(["b", "d", "a", "c"]);
    expect(rows.map((r) => r.id)).toEqual(["a", "b", "c", "d"]);
  });
  it("filterMessages returns the same array when there is no query (stable identity for useMemo)", () => {
    const rows = [{ content: "Hello" }, { content: "مرحبا" }];
    expect(filterMessages(rows, "  ")).toBe(rows);
    expect(filterMessages(rows, "hel")).toEqual([rows[0]]);
    expect(filterMessages(rows, "مرح")).toEqual([rows[1]]);
  });
  it("ConversationsScreen memoizes the list sort and filtered messages", () => {
    const src = convSrc;
    expect(src).toContain("useMemo(() => sortPinnedFirst(conversations, isPinned), [conversations])");
    expect(src).toContain("useMemo(() => filterMessages(messages, chatQueryTrim), [messages, chatQueryTrim])");
  });
});

describe("B049 no data refetch on focus", () => {
  it("does not refetch on ordinary focus, visibility or a non-persisted pageshow", () => {
    for (const [f, src] of [["App.tsx", appSrc], ["ConversationsScreen.tsx", convSrc]]) {
      expect(src, f).not.toMatch(/addEventListener\(\s*["'](focus|visibilitychange)["']/);
    }
    expect(convSrc).not.toMatch(/addEventListener\(\s*["']pageshow["']/);
    expect(appSrc).toContain('addEventListener("pageshow", onPageShow)');
    expect(appSrc).toContain("if (event.persisted) void revalidate(false)");
  });
  it("ordinary resume keeps the throttled build check", () => {
    const src = swSrc;
    expect(src).toContain("MIN_CHECK_GAP_MS = 5000");
    expect(src).toContain('RESUME_CHECK_EVENTS = ["focus", "pageshow", "online", "a30:app-resume"]');
  });
});

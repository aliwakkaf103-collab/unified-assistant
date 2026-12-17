import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const store = new Map<string, string>();
(globalThis as unknown as { localStorage: Storage }).localStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => void store.set(k, v),
  removeItem: (k: string) => void store.delete(k),
  clear: () => store.clear(),
  key: (i: number) => [...store.keys()][i] ?? null,
  get length() {
    return store.size;
  },
} as Storage;

import { attachDraftFlush, captureDraftSession, purgeDrafts, readDraft, removeDraft, setDraftScope, writeDraft } from "./drafts";

describe("drafts (per-user scoped localStorage)", () => {
  beforeEach(() => {
    store.clear();
    setDraftScope(""); // reset the module scope between tests
  });

  afterEach(() => vi.unstubAllGlobals());

  it("round-trips a draft for the scoped user", () => {
    setDraftScope("user-a");
    writeDraft("c1", "مرحبا");
    expect(readDraft("c1")).toBe("مرحبا");
    expect(store.get("a30_conv_draft_u_user-a_c1")).toBe("مرحبا");
  });

  it("reads and writes nothing without a known user", () => {
    writeDraft("c1", "hello");
    expect(readDraft("c1")).toBe("");
    expect(store.size).toBe(0);
  });

  it("keeps drafts across a same-user re-scope (B117: logout keeps drafts)", () => {
    setDraftScope("user-a");
    writeDraft("c1", "keep me");
    setDraftScope(""); // logout
    setDraftScope("user-a"); // same user signs back in
    expect(readDraft("c1")).toBe("keep me");
  });

  it("wipes the previous account's drafts when a different account signs in here", () => {
    setDraftScope("user-a");
    writeDraft("c1", "private to A");
    setDraftScope("user-b");
    expect(store.get("a30_conv_draft_u_user-a_c1")).toBeUndefined();
    expect(readDraft("c1")).toBe(""); // user-b has no draft here
  });

  it("sanitizes the user id in the storage key", () => {
    setDraftScope("us er/../x");
    writeDraft("c1", "hi");
    expect(store.get("a30_conv_draft_u_userx_c1")).toBe("hi");
  });

  it("writeDraft with blank text removes the entry", () => {
    setDraftScope("user-a");
    writeDraft("c1", "something");
    writeDraft("c1", "   ");
    expect(readDraft("c1")).toBe("");
    expect(store.get("a30_conv_draft_u_user-a_c1")).toBeUndefined();
  });

  it("removeDraft deletes only the named conversation's draft", () => {
    setDraftScope("user-a");
    writeDraft("c1", "one");
    writeDraft("c2", "two");
    removeDraft("c1");
    expect(readDraft("c1")).toBe("");
    expect(readDraft("c2")).toBe("two");
  });

  it("purgeDrafts(true) drops only legacy unscoped keys, purgeDrafts(false) drops all", () => {
    setDraftScope("user-a");
    writeDraft("c1", "scoped");
    store.set("a30_conv_draft_c9", "legacy");
    purgeDrafts(true);
    expect(store.get("a30_conv_draft_c9")).toBeUndefined();
    expect(readDraft("c1")).toBe("scoped");
    purgeDrafts(false);
    expect(readDraft("c1")).toBe("");
  });

  function mockLifecycle() {
    const win = new EventTarget();
    const doc = Object.assign(new EventTarget(), { visibilityState: "hidden" });
    vi.stubGlobal("window", win);
    vi.stubGlobal("document", doc);
    return { win, doc };
  }

  it("does not let an old pagehide listener write into the next account", () => {
    const { win } = mockLifecycle();
    setDraftScope("user-a");
    const detach = attachDraftFlush(() => ({ id: "new", text: "private to A" }));
    setDraftScope("user-b");
    writeDraft("new", "B's text");
    win.dispatchEvent(new Event("pagehide"));
    detach();
    expect(readDraft("new")).toBe("B's text");
  });

  it("ignores an old visibility handler after logout and a same-user sign-in", () => {
    const { doc } = mockLifecycle();
    setDraftScope("user-a");
    const detach = attachDraftFlush(() => ({ id: "c1", text: "stale draft" }));
    setDraftScope("");
    setDraftScope("user-a");
    writeDraft("c1", "current draft");
    doc.dispatchEvent(new Event("visibilitychange"));
    detach();
    expect(readDraft("c1")).toBe("current draft");
  });

  it("retains functioning pagehide and hidden-tab autosave in the same session", () => {
    const { win, doc } = mockLifecycle();
    setDraftScope("user-a");
    let text = "draft from pagehide";
    const detach = attachDraftFlush(() => ({ id: "new", text }));
    win.dispatchEvent(new Event("pagehide"));
    expect(readDraft("new")).toBe(text);
    text = "draft while hidden";
    doc.dispatchEvent(new Event("visibilitychange"));
    expect(readDraft("new")).toBe(text);
    detach();
  });

  it("will not read, write or delete through a delayed callback from an old login", () => {
    setDraftScope("user-a");
    const oldComposer = captureDraftSession();
    setDraftScope("user-b");
    writeDraft("new", "B's draft");
    oldComposer.write("new", "A's draft");
    expect(oldComposer.read("new")).toBe("");
    oldComposer.remove("new");
    expect(readDraft("new")).toBe("B's draft");
  });

  it("a stale tab does not recreate its previous account's purged draft", () => {
    setDraftScope("user-a");
    const oldTab = captureDraftSession();
    oldTab.write("new", "A's draft");
    store.delete("a30_conv_draft_u_user-a_new");
    store.set("a30_draft_last_user", "user-b");
    oldTab.write("new", "A's stale draft");
    expect(store.get("a30_conv_draft_u_user-a_new")).toBeUndefined();
  });

});

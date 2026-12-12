import { beforeEach, describe, expect, it } from "vitest";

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

import { purgeDrafts, readDraft, removeDraft, setDraftScope, writeDraft } from "./drafts";

describe("drafts (per-user scoped localStorage)", () => {
  beforeEach(() => {
    store.clear();
    setDraftScope(""); // reset the module scope between tests
  });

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
});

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

import { captureDraftSession, purgeDrafts, setDraftScope } from "./drafts";

const readDraft = (id: string) => captureDraftSession().read(id);
const writeDraft = (id: string, text: string) => captureDraftSession().write(id, text);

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
    expect([...store.entries()].some(([key, value]) => key.startsWith("a30_conv_draft_u_user-a_c1|draft|") && value.includes("مرحبا"))).toBe(true);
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
    expect([...store.keys()].some((key) => key.startsWith("a30_conv_draft_u_user-a_c1"))).toBe(false);
    expect(readDraft("c1")).toBe(""); // user-b has no draft here
  });

  it("sanitizes the user id in the storage key", () => {
    setDraftScope("us er/../x");
    writeDraft("c1", "hi");
    expect([...store.entries()].some(([key, value]) => key.startsWith("a30_conv_draft_u_userx_c1|draft|") && value.includes("hi"))).toBe(true);
  });

  it("a blank edit wins without exposing an older revision", () => {
    setDraftScope("user-a");
    const first = captureDraftSession(), second = captureDraftSession();
    first.write("c1", "something");
    second.write("c1", "");
    expect(readDraft("c1")).toBe("");
  });

  it("does not resurrect a superseded editor or legacy draft after an acknowledged send", () => {
    setDraftScope("user-a");
    store.set("a30_conv_draft_u_user-a_c1", "older legacy version");
    const older = captureDraftSession(), sending = captureDraftSession();
    const previous = older.write("c1", "earlier tab's version")!;
    const sent = sending.write("c1", "confirmed latest")!;
    expect(sending.removeIfUnchanged("c1", sent)).toBe(true);
    sending.pruneAcknowledgedCopy("c1", sent);
    expect(captureDraftSession().read("c1")).toBe("");
    expect(sending.recoverExact("c1", previous)).toEqual(previous);
    expect(store.get("a30_conv_draft_u_user-a_c1")).toBe("older legacy version");
    const fresh = older.write("c1", "a genuinely new edit")!;
    expect(fresh.tick).toBeGreaterThan(sent.tick);
    expect(sending.read("c1")).toBe("a genuinely new edit");
  });

  it("does not reactivate the superseded origin when the latest temporary draft moves", async () => {
    setDraftScope("user-a");
    const first = captureDraftSession(), second = captureDraftSession();
    const previous = first.write("new", "old temporary text")!;
    const current = second.write("new", "latest temporary text")!;
    expect(await second.moveNewDraft("c1", current, () => true)).toBe("moved");
    expect(captureDraftSession().read("new")).toBe("");
    expect(second.recoverExact("new", previous)).toEqual(previous);
    expect(second.read("c1")).toBe("latest temporary text");
  });

  it("still reads legacy text and consumes only the named conversation", () => {
    setDraftScope("user-a");
    store.set("a30_conv_draft_u_user-a_c1", "legacy one");
    const editor = captureDraftSession();
    editor.write("c2", "two");
    const first = editor.snapshot("c1")!;
    expect(first.text).toBe("legacy one");
    expect(editor.removeIfUnchanged("c1", first)).toBe(true);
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

  it("moves the exact temporary revision and cannot clear a newer edit", async () => {
    setDraftScope("user-a");
    const editor = captureDraftSession(), second = captureDraftSession();
    const first = editor.write("new", "first tab")!;
    expect(await editor.moveNewDraft("c1", first, () => true)).toBe("moved");
    expect(editor.read("new")).toBe("");
    expect(editor.read("c1")).toBe("first tab");
    second.write("c1", "newer draft");
    expect(editor.removeIfUnchanged("c1", first)).toBe(false);
    expect(editor.read("c1")).toBe("newer draft");
  });

  it("rejects a changed source revision without creating a destination copy", async () => {
    setDraftScope("user-a");
    const editor = captureDraftSession(), second = captureDraftSession();
    const first = editor.write("new", "same typed characters")!;
    second.write("new", "same typed characters"); // different revision, exact same text
    expect(await editor.moveNewDraft("c1", first, () => true)).toBe("sourceChanged");
    expect(editor.read("new")).toBe("same typed characters");
    expect(editor.read("c1")).toBe("");
  });

  it.each(["throws", "discards"])("keeps the source when a destination write %s", async (failure) => {
    setDraftScope("user-a");
    const editor = captureDraftSession();
    const expected = editor.write("new", "still unsent")!;
    const realSet = localStorage.setItem;
    const replace = vi.spyOn(localStorage, "setItem").mockImplementation((key, value) => {
      if (key.startsWith("a30_conv_draft_u_user-a_c1|draft|")) {
        if (failure === "throws") throw new DOMException("fixture", "QuotaExceededError");
        return;
      }
      realSet(key, value);
    });
    try {
      expect(await editor.moveNewDraft("c1", expected, () => true)).toBe("destinationUncertain");
      expect(editor.read("new")).toBe("still unsent");
      expect(editor.read("c1")).toBe("");
    } finally { replace.mockRestore(); }
  });

  it("preserves the original when a written destination cannot be read back", async () => {
    setDraftScope("user-a");
    const editor = captureDraftSession();
    const expected = editor.write("new", "original verified draft")!;
    const realGet = localStorage.getItem;
    const replace = vi.spyOn(localStorage, "getItem").mockImplementation((key) => {
      if (key.startsWith("a30_conv_draft_u_user-a_c1|draft|") && realGet(key)) throw new Error("fixture read failure");
      return realGet(key);
    });
    try {
      expect(await editor.moveNewDraft("c1", expected, () => true)).toBe("destinationUncertain");
      expect(editor.read("new")).toBe("original verified draft");
      expect([...store.keys()].some(key => key.includes("_new|clear|"))).toBe(false);
    } finally { replace.mockRestore(); }
    expect(editor.read("c1")).toBe("original verified draft"); // unconfirmed copy was not erased
  });

  it("keeps two distinct recoverable copies if a tab edits during a failed cleanup", async () => {
    setDraftScope("user-a");
    const editor = captureDraftSession(), second = captureDraftSession();
    const expected = editor.write("new", "confirmed destination copy")!;
    const realSet = localStorage.setItem;
    const replace = vi.spyOn(localStorage, "setItem").mockImplementation((key, value) => {
      if (key.startsWith("a30_conv_draft_u_user-a_new|clear|")) {
        second.write("new", "newer original copy");
        throw new DOMException("fixture cleanup failure", "QuotaExceededError");
      }
      realSet(key, value);
    });
    try {
      expect(await editor.moveNewDraft("c1", expected, () => true)).toBe("cleanupUncertain");
      expect(editor.read("new")).toBe("newer original copy");
      expect(editor.read("c1")).toBe("confirmed destination copy");
    } finally { replace.mockRestore(); }
  });

  it("cannot clobber a separate edit interleaved with a successful cleanup marker", () => {
    setDraftScope("user-a");
    const editor = captureDraftSession(), second = captureDraftSession();
    const expected = editor.write("c1", "sent snapshot")!;
    const realSet = localStorage.setItem;
    const replace = vi.spyOn(localStorage, "setItem").mockImplementation((key, value) => {
      if (key.startsWith("a30_conv_draft_u_user-a_c1|clear|")) second.write("c1", "newer durable edit");
      realSet(key, value);
    });
    try {
      expect(editor.removeIfUnchanged("c1", expected)).toBe(false);
      expect(editor.read("c1")).toBe("newer durable edit");
      expect([...store.values()].some((raw) => raw.includes("newer durable edit"))).toBe(true);
    } finally { replace.mockRestore(); }
  });

  it("keeps recovery pointers scoped by project and account, without deleting draft copies", () => {
    setDraftScope("user-a");
    const editor = captureDraftSession();
    const attempted = editor.write("new", "safe saved text")!;
    expect(editor.recordRecovery("p1", { id: "c1", reason: "pending", attempted })).toBe(true);
    expect(editor.readRecoveries("p2")).toEqual({ records: [], complete: true });
    expect(captureDraftSession().readRecoveries("p1")).toEqual({ records: [{ id: "c1", reason: "pending", attempted }], complete: true });
    expect(editor.recordRecovery("p1", { id: "c1", reason: "cleanupUncertain", attempted })).toBe(true);
    editor.forgetRecovery("p2", "c1");
    expect(editor.readRecoveries("p1").records[0]?.reason).toBe("cleanupUncertain");
    editor.forgetRecovery("p1", "c1");
    expect(editor.readRecoveries("p1")).toEqual({ records: [], complete: true });
    expect(editor.read("new")).toBe("safe saved text");
    expect(editor.recordRecovery("p1", { id: "c1", reason: "pending", attempted })).toBe(true);
    setDraftScope("user-b");
    expect(editor.readRecoveries("p1")).toEqual({ records: [], complete: false });
    expect(captureDraftSession().readRecoveries("p1")).toEqual({ records: [], complete: true });
  });

  it("returns readable attempts without claiming the scan is complete when another record is unreadable", () => {
    setDraftScope("user-a");
    const editor = captureDraftSession();
    const one = { id: "c1", reason: "pending", attempted: editor.write("new", "first")! } as const;
    const two = { id: "c2", reason: "destinationUncertain", attempted: editor.write("new", "second")! } as const;
    expect(editor.recordRecovery("p1", one)).toBe(true);
    expect(editor.recordRecovery("p1", two)).toBe(true);
    const read = localStorage.getItem;
    const key = "a30_conv_draft_u_user-a_new|recovery|p1|c1";
    const before = read(key);
    const mocked = vi.spyOn(localStorage, "getItem").mockImplementation((k) => {
      if (k === key) throw new Error("fixture scan failure");
      return read(k);
    });
    try { expect(editor.readRecoveries("p1")).toEqual({ complete: false, records: [two] }); }
    finally { mocked.mockRestore(); }
    expect(read(key)).toBe(before);
    expect(editor.readRecoveries("p1")).toEqual({ complete: true, records: [two, one] });
  });

  it("will not read, write or hide through a delayed callback from an old login", () => {
    setDraftScope("user-a");
    const oldComposer = captureDraftSession();
    const before = oldComposer.write("new", "old user A")!;
    setDraftScope("user-b");
    writeDraft("new", "B's draft");
    oldComposer.write("new", "A's draft");
    expect(oldComposer.read("new")).toBe("");
    expect(oldComposer.removeIfUnchanged("new", before)).toBe(false);
    expect(readDraft("new")).toBe("B's draft");
  });

  it("a stale tab does not recreate its previous account's purged draft", () => {
    setDraftScope("user-a");
    const oldTab = captureDraftSession();
    oldTab.write("new", "A's draft");
    for (const key of store.keys()) if (key.startsWith("a30_conv_draft_u_user-a_new")) store.delete(key);
    store.set("a30_draft_last_user", "user-b");
    oldTab.write("new", "A's stale draft");
    expect([...store.keys()].some((key) => key.startsWith("a30_conv_draft_u_user-a_new"))).toBe(false);
  });

});

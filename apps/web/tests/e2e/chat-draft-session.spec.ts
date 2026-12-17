import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

test.use({ viewport: { width: 393, height: 751 }, hasTouch: true, isMobile: true, serviceWorkers: "block" });

test("pagehide immediately after changing chats does not move an unsent draft across chats", async ({ page }) => {
  await page.route("**/*", (route) => new URL(route.request().url()).hostname === "127.0.0.1"
    ? route.continue() : route.abort());
  const state = newMockState({ authenticated: true, conversations: ["One", "Two"].map((title, index) => ({
    id: `c${index + 1}`, title: `Draft chat ${title}`, project_id: "p1", created_at: "2026-12-04T09:00:00Z",
    updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "synthetic fixture",
  })) });
  await page.addInitScript(() => {
    document.cookie = "a30_session_hint=1; Path=/";
    localStorage.setItem("ai_pref_lang", "en");
  });
  await installMockApi(page, state);
  await page.goto("/");
  await page.locator(".bottom-tabs .tab").nth(2).dispatchEvent("click");
  await page.getByRole("button", { name: "Back" }).dispatchEvent("click");
  const chat = (title: string) => page.locator(".conv-row-btn").filter({ hasText: `Draft chat ${title}` });
  const composer = page.getByPlaceholder(/type your message/i);
  await chat("One").dispatchEvent("click");
  await composer.fill("Synthetic draft in chat one");
  await page.getByRole("button", { name: "Back" }).dispatchEvent("click");
  await chat("Two").evaluate((button) => {
    (button as HTMLButtonElement).click();
    window.dispatchEvent(new Event("pagehide"));
  });
  await expect(composer).toHaveValue("");
  expect(await persistedDraft(page, "u1", "c2")).toBeNull();
  await composer.fill("Synthetic draft in chat two");
  await page.goto("/");
  await page.locator(".bottom-tabs .tab").nth(2).dispatchEvent("click");
  await page.getByRole("button", { name: "Back" }).dispatchEvent("click");
  await chat("One").dispatchEvent("click");
  await expect(composer).toHaveValue("Synthetic draft in chat one");
  await page.getByRole("button", { name: "Back" }).dispatchEvent("click");
  await chat("Two").dispatchEvent("click");
  await expect(composer).toHaveValue("Synthetic draft in chat two");
  expect(state.calls.some(({ path, method }) => path.endsWith("/messages") && method === "POST")).toBe(false);
});

async function persistedDraft(page: import("@playwright/test").Page, account: string, id: string): Promise<string | null> {
  const base = `a30_conv_draft_u_${account}_${id}`;
  const { legacy, rows, masks } = await page.evaluate((prefix) => {
    const raw = Object.keys(localStorage).filter((key) => key.startsWith(`${prefix}|`));
    return { legacy: localStorage.getItem(prefix),
      rows: raw.filter((key) => key.startsWith(`${prefix}|draft|`)).map((key) => JSON.parse(localStorage.getItem(key)!)),
      masks: raw.filter((key) => key.startsWith(`${prefix}|clear|`)).map((key) => JSON.parse(localStorage.getItem(key)!)),
    };
  }, base);
  const laterFirst = (a: { tick: number; writer: string }, b: { tick: number; writer: string }) =>
    b.tick - a.tick || (a.writer > b.writer ? -1 : a.writer < b.writer ? 1 : 0);
  const newest = rows.sort(laterFirst)[0];
  const lastRetired = masks.filter((mask) => mask.tick > 0).sort(laterFirst)[0];
  if (lastRetired && (!newest || laterFirst(newest, lastRetired) >= 0)) return null;
  if (newest) return newest.text || null;
  return masks.some((mask) => mask.tick === 0 && mask.text === legacy) ? null : legacy;
}

async function openSyntheticChats(page: import("@playwright/test").Page) {
  await page.route("**/*", (route) => new URL(route.request().url()).hostname === "127.0.0.1"
    ? route.continue() : route.abort());
  const state = newMockState({ authenticated: true, conversations: ["One", "Two"].map((title, index) => ({
    id: `c${index + 1}`, title: `Draft chat ${title}`, project_id: "p1", created_at: "2026-12-04T09:00:00Z",
    updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "synthetic fixture",
  })) });
  await page.addInitScript(() => {
    document.cookie = "a30_session_hint=1; Path=/";
    localStorage.setItem("ai_pref_lang", "en");
  });
  await installMockApi(page, state);
  return {
    state, composer: page.getByPlaceholder(/type your message/i),
    open: async (title: string) => {
      await expect(page.getByRole("combobox", { name: "Active Project" })).toHaveValue("p1");
      const row = page.locator(".conv-row-btn").filter({ hasText: `Draft chat ${title}` });
      await expect(async () => {
        const back = page.getByRole("button", { name: "Back" });
        if (!(await row.isVisible()) && await back.isVisible()) await back.click({ timeout: 500 });
        await expect(row).toBeVisible({ timeout: 300 });
      }).toPass({ timeout: 4000 });
      await row.click();
    },
    start: async () => { await page.goto("/"); },
    send: () => page.locator(".conv-composer button[type=submit]").click(),
  };
}

function barrier() {
  let open!: () => void;
  const wait = new Promise<void>((resolve) => { open = resolve; });
  return { open, wait };
}

test("a delayed failed send stays in its original chat", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const started = barrier(), finish = barrier();
  await page.route("**/conversations/c1/messages", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    started.open();
    await finish.wait;
    return route.fulfill({ status: 503, json: { error: { code: "SERVICE_UNAVAILABLE", message: "Fixture failed" } } });
  });
  await chat.start();
  await chat.open("One");
  await page.evaluate(() => localStorage.setItem("a30_conv_draft_u_u1_c2", "Synthetic draft in two"));
  await chat.composer.fill("Synthetic send from one");
  await chat.send();
  await started.wait;
  await chat.open("Two");
  const completed = page.waitForResponse((r) => r.url().endsWith("/c1/messages") && r.status() === 503);
  finish.open();
  await completed;
  await expect(page.locator(".msg-typing")).toHaveCount(0);
  await expect(chat.composer).toHaveValue("Synthetic draft in two");
  await expect(page.locator(".msg-failed")).toHaveCount(0);
  await chat.open("One");
  await expect(page.locator(".msg-failed")).toContainText("Synthetic send from one");
});

test("a late new-chat creation cannot replace another editor or post after leaving it", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const started = barrier(), finish = barrier();
  await page.route("**/api/v1/conversations", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    started.open();
    await finish.wait;
    return route.fulfill({ status: 201, json: { data: { id: "created-in-fixture" } } });
  });
  await chat.start();
  await page.evaluate(() => localStorage.setItem("a30_conv_draft_u_u1_c2", "Keep this second editor"));
  await chat.composer.fill("Synthetic first send");
  await chat.send();
  await started.wait;
  await chat.open("Two");
  const completed = page.waitForResponse((r) => r.url().endsWith("/api/v1/conversations") && r.status() === 201);
  finish.open();
  await completed;
  await expect(page.locator(".msg-typing")).toHaveCount(0);
  await expect(chat.composer).toHaveValue("Keep this second editor");
  expect(chat.state.calls.filter((x) => x.method === "POST" && x.path.endsWith("/messages"))).toEqual([]);
});

test("a delayed transcription cannot edit the chat open after its recording", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const started = barrier(), finish = barrier();
  await page.addInitScript(() => {
    class FixtureRecorder {
      static isTypeSupported() { return true; }
      state = "inactive";
      ondataavailable?: (event: { data: Blob }) => void;
      onstop?: () => void;
      start() { this.state = "recording"; }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["fixture audio bytes"], { type: "audio/webm" }) });
        this.onstop?.();
      }
    }
    Object.defineProperty(window, "MediaRecorder", { value: FixtureRecorder });
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) } });
  });
  await page.route("**/api/v1/chat/transcribe", async (route) => {
    started.open();
    await finish.wait;
    return route.fulfill({ json: { data: { text: "Synthetic transcript from chat one" } } });
  });
  await chat.start();
  await chat.open("One");
  await page.getByRole("button", { name: "Record voice" }).click();
  await page.getByRole("button", { name: "Stop recording" }).click();
  await started.wait;
  await chat.open("Two");
  await chat.composer.fill("Other editor only");
  const completed = page.waitForResponse((response) => response.url().endsWith("/chat/transcribe"));
  finish.open();
  await completed;
  await expect(page.getByRole("button", { name: "Record voice" })).toBeEnabled();
  await expect(chat.composer).toHaveValue("Other editor only");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  expect(await persistedDraft(page, "u1", "c2")).toBe("Other editor only");
});

test("expiry saves the last valid keystrokes and does not let a stale editor overwrite them", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  await chat.start();
  await chat.open("One");
  await chat.composer.fill("Previous synthetic snapshot");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  await chat.composer.evaluate((node) => {
    const edit = node as HTMLTextAreaElement;
    const apply = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
    const type = (text: string) => { apply.call(edit, text); edit.dispatchEvent(new Event("input", { bubbles: true })); };
    type("Last valid text before expiry");
    window.dispatchEvent(new CustomEvent("a30:session-expired"));
    type("Stale text after expiry");
    window.dispatchEvent(new Event("pagehide"));
  });
  await expect(chat.composer).toHaveCount(0);
  expect(await persistedDraft(page, "u1", "c1")).toBe("Last valid text before expiry");
  await page.getByLabel(/email/i).first().fill("qa@example.test");
  await page.locator('input[type="password"]').first().fill("synthetic-password-only");
  await page.locator('form button[type="submit"], form .btn-primary').first().click();
  await chat.open("One");
  await expect(chat.composer).toHaveValue("Last valid text before expiry");
  expect(chat.state.calls.some(({ path, method }) => path === "/auth/session" && method === "POST")).toBe(true);
});

test("a second verified tab does not replace the shared generation; an A-to-B transition hides the old editor", async ({ page, context }) => {
  const sameSignIn = await context.newPage();
  const a = await openSyntheticChats(page);
  const otherTab = await openSyntheticChats(sameSignIn);
  const key = "a30_auth_session_generation";
  let userId = "u1", held: ReturnType<typeof barrier> | undefined;
  const replyAs = async (route: import("@playwright/test").Route) => {
    const owner = userId, wait = held;
    if (wait) await wait.wait;
    return route.fulfill({ json: { data: { user: { id: owner, display_name: owner, role: "owner" }, tenant: { id: "t1" } } } });
  };
  await page.route("**/api/v1/me", replyAs);
  await sameSignIn.route("**/api/v1/me", replyAs);
  await page.addInitScript((storageKey) => {
    if (!localStorage.getItem(storageKey)) localStorage.setItem(storageKey, "verified-fixture-generation-A");
  }, key);
  await a.start();
  await a.open("One");
  await a.composer.fill("Private A draft");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  const before = await page.evaluate((storageKey) => localStorage.getItem(storageKey), key);
  await otherTab.start();
  await otherTab.open("One");
  await expect(otherTab.composer).toHaveValue("Private A draft");
  expect(await sameSignIn.evaluate((storageKey) => localStorage.getItem(storageKey), key)).toBe(before);
  await expect(a.composer).toHaveValue("Private A draft");
  held = barrier();
  userId = "u2";
  await sameSignIn.evaluate((storageKey) => localStorage.setItem(storageKey, "verified-fixture-generation-B"), key);
  await expect(a.composer).toHaveCount(0);
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  expect(await persistedDraft(page, "u2", "c1")).toBeNull();
  held.open();
  await a.open("One");
  await expect(a.composer).toHaveValue("");
  await a.composer.fill("Only B's synthetic draft");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  expect(await persistedDraft(page, "u2", "c1")).toBe("Only B's synthetic draft");
  expect(await persistedDraft(page, "u1", "c1")).toBeNull();
});

test("restoring a parked page hides the old editor until fresh same-account identity and draft", async ({ page, context }) => {
  const writer = await context.newPage();
  const chat = await openSyntheticChats(page);
  const writerChat = await openSyntheticChats(writer);
  const revalidating = barrier(), release = barrier();
  let delayMe = false;
  await page.route("**/api/v1/me", async (route) => {
    if (delayMe) { revalidating.open(); await release.wait; }
    return route.fallback();
  });
  await chat.start();
  await chat.open("One");
  await chat.composer.fill("Old parked editor");
  await page.evaluate(() => {
    window.dispatchEvent(new PageTransitionEvent("pagehide", { persisted: true }));
    if (getComputedStyle(document.getElementById("a30-verified-account")!).display !== "none") throw new Error("parked identity not hidden");
  });
  await writerChat.start();
  await writerChat.open("One");
  await writerChat.composer.fill("Newest verified saved draft");
  delayMe = true;
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })));
  await revalidating.wait;
  await expect(chat.composer).toHaveCount(0);
  release.open();
  await chat.open("One");
  await expect(chat.composer).toHaveValue("Newest verified saved draft");
  expect(await persistedDraft(page, "u1", "c1")).toBe("Newest verified saved draft");
});

test("a successful pending send cannot clear text typed after that send started", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const started = barrier(), finish = barrier();
  await page.route("**/conversations/c1/messages", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    started.open();
    await finish.wait;
    return route.fallback();
  });
  await chat.start();
  await chat.open("One");
  await chat.composer.fill("Original synthetic message");
  await chat.send();
  await started.wait;
  await chat.composer.fill("Newer same-chat draft");
  finish.open();
  await expect(page.getByText("Original synthetic message", { exact: true })).toBeVisible();
  await expect(chat.composer).toHaveValue("Newer same-chat draft");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  expect(await persistedDraft(page, "u1", "c1")).toBe("Newer same-chat draft");
});

test("assigned chat owns the saved draft and leaves the new-chat slot available", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const posted = barrier(), finish = barrier();
  await page.route("**/api/v1/conversations", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    return route.fulfill({ status: 201, json: { data: { id: "assigned-c3" } } });
  });
  await page.route("**/conversations/assigned-c3/messages", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    posted.open();
    await finish.wait;
    return route.fulfill({ status: 201, json: { data: { id: "sent-m3" } } });
  });
  await chat.start();
  await chat.composer.fill("Temporary synthetic text");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  await chat.send();
  await posted.wait;
  const slots = { temp: await persistedDraft(page, "u1", "new"), assigned: await persistedDraft(page, "u1", "assigned-c3") };
  finish.open();
  expect(slots).toEqual({ temp: null, assigned: "Temporary synthetic text" });
});

test("a last valid edit is saved before a different tab could expire it", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  await chat.start();
  await chat.open("One");
  const savedWhileVerified = await chat.composer.evaluate((node) => {
    const edit = node as HTMLTextAreaElement;
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(edit, "Last valid synthetic key event");
    edit.dispatchEvent(new Event("input", { bubbles: true }));
    const key = Object.keys(localStorage).find((entry) => entry.startsWith("a30_conv_draft_u_u1_c1|draft|"));
    return key ? JSON.parse(localStorage.getItem(key)!).text : null;
  });
  expect(savedWhileVerified).toBe("Last valid synthetic key event");
});

test("retry with a document stays in the original conversation and keeps another draft", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const attempts: unknown[] = [];
  let uploads = 0;
  await page.route("**/api/v1/documents/upload", (route) => {
    uploads++;
    return route.fulfill({ json: { data: { document_id: "synthetic-doc", status: "ready" } } });
  });
  await page.route("**/api/v1/conversations/*/messages", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    attempts.push([new URL(route.request().url()).pathname, route.request().postDataJSON()]);
    if (attempts.length === 1) return route.fulfill({ status: 503, json: { error: { code: "SERVICE_UNAVAILABLE" } } });
    return route.fallback();
  });
  await chat.start();
  await chat.open("One");
  await page.locator(".conv-composer input[type=file]").setInputFiles({name: "local-fixture.txt", mimeType: "text/plain", buffer: Buffer.from("synthetic document")});
  await chat.composer.fill("Original text and attachment");
  await chat.send();
  await expect(page.locator(".msg-failed")).toBeVisible();
  await chat.open("Two");
  await chat.composer.fill("Keep this unrelated text");
  await expect(page.locator(".msg-failed")).toHaveCount(0);
  await chat.open("One");
  await page.locator(".msg-failed").getByRole("button", { name: "Retry" }).click();
  await expect(page.locator(".msg-failed")).toHaveCount(0);
  expect(uploads).toBe(1);
  expect(attempts).toHaveLength(2);
  expect(attempts[0]).toEqual(attempts[1]);
  expect(attempts[1]).toEqual(["/api/v1/conversations/c1/messages", {content: "Original text and attachment", attachments: [{type: "document", document_id: "synthetic-doc", filename: "local-fixture.txt", mime_type: "text/plain"}]}]);
  expect(await persistedDraft(page, "u1", "c2")).toBe("Keep this unrelated text");
});

test("retry of a temporary failure follows the assigned chat even when it fails again", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  let creations = 0, sendAttempts = 0;
  await page.route("**/api/v1/conversations", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    creations++;
    return creations === 1 ? route.fulfill({ status: 503, json: {} }) :
      route.fulfill({ status: 201, json: { data: { id: "assigned-retry" } } });
  });
  await page.route("**/api/v1/conversations/assigned-retry/messages", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    sendAttempts++;
    return sendAttempts === 1 ? route.fulfill({ status: 503, json: {} }) : route.fallback();
  });
  await chat.start();
  await chat.composer.fill("Temporary failed send belongs to the assigned chat");
  await chat.send();
  const retry = page.locator(".msg-failed").getByRole("button", { name: "Retry" });
  await retry.click();
  await expect.poll(() => sendAttempts).toBe(1);
  await expect(retry).toBeEnabled();
  await retry.click();
  await expect(page.locator(".msg-failed")).toHaveCount(0);
  expect(creations).toBe(2);
  expect(sendAttempts).toBe(2);
  expect(await persistedDraft(page, "u1", "new")).toBeNull();
});

test("the browser session cookie change hides A even before a storage event", async ({ page, context }) => {
  const other = await context.newPage();
  const chat = await openSyntheticChats(page);
  await openSyntheticChats(other);
  let switched = false;
  const checking = barrier(), ready = barrier();
  await page.addInitScript(() => {
    if (!document.cookie.includes("a30_browser_session_generation="))
      document.cookie = "a30_browser_session_generation=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; Path=/";
  });
  await page.route("**/api/v1/me", async (route) => {
    if (!switched) return route.fallback();
    checking.open();
    await ready.wait;
    return route.fulfill({ json: { data: { user: { id: "u2", display_name: "Synthetic B", role: "owner" }, tenant: { id: "t2" } } } });
  });
  await chat.start();
  await chat.open("One");
  await chat.composer.fill("A's existing private draft");
  await other.goto("/");
  switched = true;
  await other.evaluate(() => {
    document.cookie = "a30_browser_session_generation=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb; Path=/";
  });
  await checking.wait;
  await expect(chat.composer).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("a30_auth_session_generation"))).toBeNull();
  ready.open();
  await chat.open("One");
  await expect(chat.composer).toHaveValue("");
  expect(await persistedDraft(page, "u2", "c1")).toBeNull();
});

test("a rejected destination draft write preserves the source and identifies the empty chat", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const messagePosts: string[] = [];
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key === "a30_conv_draft_u_u1_empty-c3" || key.includes("empty-c3|draft|")) throw new DOMException("fixture quota", "QuotaExceededError");
      return save.call(this, key, value);
    };
  });
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "empty-c3" } } }) : route.fallback());
  await page.route("**/api/v1/conversations/*/messages", (route) => {
    if (route.request().method() === "POST") messagePosts.push(new URL(route.request().url()).pathname);
    return route.fallback();
  });
  await chat.start();
  await chat.composer.fill("Unsent draft must survive a quota error");
  await chat.send();
  const notice = page.getByText("An empty chat was created, but no message was sent.", { exact: true });
  await expect(notice).toBeVisible();
  await expect(chat.composer).toHaveValue("Unsent draft must survive a quota error");
  expect(await persistedDraft(page, "u1", "new")).toBe("Unsent draft must survive a quota error");
  expect(messagePosts).toEqual([]);
  const opened = page.waitForRequest(r => r.url().includes("/conversations/empty-c3/messages?"));
  await page.getByRole("button", {name: "Open empty chat"}).click();
  expect((await opened).method()).toBe("GET");
  expect(messagePosts).toEqual([]);
});

test("real cross-tab expiry keeps the last valid edit for the same verified user", async ({ page, context }) => {
  const peer = await context.newPage();
  const draftTab = await openSyntheticChats(page);
  const peerTab = await openSyntheticChats(peer);
  let expired = false;
  const checking = barrier(), rejectIdentity = barrier();
  await page.route("**/api/v1/me", async (route) => {
    if (!expired) return route.fallback();
    checking.open();
    await rejectIdentity.wait;
    return route.fulfill({ status: 401, json: { error: { code: "UNAUTHENTICATED" } } });
  });
  await draftTab.start();
  await draftTab.open("One");
  await peerTab.start();
  await peerTab.open("Two");
  // No pagehide or timer flush. The last ordinary edit is already durable.
  await draftTab.composer.fill("Last edit before another tab expired the session");
  expired = true;
  await peer.evaluate(() => window.dispatchEvent(new CustomEvent("a30:session-expired")));
  await checking.wait;
  await expect(draftTab.composer).toHaveCount(0);
  rejectIdentity.open();
  await expect(page.locator(".login-card")).toBeVisible();
  expect(await persistedDraft(page, "u1", "c1")).toBe("Last edit before another tab expired the session");
  expired = false;
  await page.getByLabel(/email/i).first().fill("qa@example.test");
  await page.locator('input[type="password"]').first().fill("synthetic-password-only");
  await page.locator('form button[type="submit"], form .btn-primary').first().click();
  await draftTab.open("One");
  await expect(draftTab.composer).toHaveValue("Last edit before another tab expired the session");
});

test("an independently saved destination draft is never overwritten by a temporary draft", async ({ page, context }) => {
  const writer = await context.newPage();
  const chat = await openSyntheticChats(page);
  const second = await openSyntheticChats(writer);
  second.state.conversations.push({ ...second.state.conversations[0]!, id: "destination-c3", title: "Draft chat Destination" });
  const created = barrier(), finish = barrier();
  const messagePosts: string[] = [];
  await page.route("**/api/v1/conversations", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    created.open();
    await finish.wait;
    return route.fulfill({ status: 201, json: { data: { id: "destination-c3" } } });
  });
  await page.route("**/api/v1/conversations/*/messages", (route) => {
    if (route.request().method() === "POST") messagePosts.push(new URL(route.request().url()).pathname);
    return route.fallback();
  });
  await chat.start();
  await second.start();
  await second.open("Destination");
  await chat.composer.fill("First tab unsent draft");
  await chat.send();
  await created.wait;
  await second.composer.fill("Independently saved newer draft");
  const actualRevision = () => page.evaluate(() => {
    const stem = "a30_conv_draft_u_u1_destination-c3|draft|";
    return Object.keys(localStorage).some((key) => {
      if (!key.startsWith(stem)) return false;
      const stored = localStorage.getItem(key);
      if (!stored) return false;
      const record = JSON.parse(stored);
      return record.text === "Independently saved newer draft" && Number.isSafeInteger(record.tick) && record.tick > 0 &&
        typeof record.writer === "string" && record.writer.length > 0 && key === stem + record.writer;
    });
  });
  await expect.poll(actualRevision).toBe(true);
  finish.open();
  await expect(page.getByText("An empty chat was created, but no message was sent.", { exact: true })).toBeVisible();
  expect({ temp: await persistedDraft(page, "u1", "new"), target: await persistedDraft(page, "u1", "destination-c3") })
    .toEqual({ temp: "First tab unsent draft", target: "Independently saved newer draft" });
  expect(messagePosts).toEqual([]);
});

test("another tab's newer temporary edit stops an older pending create from sending", async ({ page, context }) => {
  const other = await context.newPage();
  const a = await openSyntheticChats(page), b = await openSyntheticChats(other);
  const requested = barrier(), assign = barrier();
  let sent = 0;
  await page.route("**/api/v1/conversations", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    requested.open();
    await assign.wait;
    return route.fulfill({ status: 201, json: { data: { id: "created-but-unowned" } } });
  });
  await page.route("**/conversations/created-but-unowned/messages", (route) => {
    if (route.request().method() === "POST") sent++;
    return route.fallback();
  });
  await a.start();
  await b.start();
  await a.composer.fill("Earlier snapshot from tab A");
  await a.send();
  await requested.wait;
  await b.composer.fill("Newer staged draft from tab B");
  assign.open();
  await expect(page.getByText("An empty chat was created, but no message was sent.", { exact: true })).toBeVisible();
  expect(sent).toBe(0);
  await expect(b.composer).toHaveValue("Newer staged draft from tab B");
});

test("opening an empty chat pauses with unsent attachments and a failed opening keeps its notice", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  let emptyReads = 0, sent = 0;
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key === "a30_conv_draft_u_u1_empty-with-notice" || key.includes("empty-with-notice|")) throw new DOMException("fixture quota", "QuotaExceededError");
      return save.call(this, key, value);
    };
  });
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "empty-with-notice" } } }) : route.fallback());
  await page.route("**/api/v1/documents/upload", (route) => route.fulfill({ json: { data: { document_id: "keep-original", status: "ready" } } }));
  await page.route("**/api/v1/conversations/empty-with-notice/messages*", (route) => {
    if (route.request().method() === "POST") sent++;
    else emptyReads++;
    return route.fulfill({ status: 503, json: { error: { code: "SERVICE_UNAVAILABLE" } } });
  });
  await chat.start();
  await chat.composer.fill("Text and file stay in the originating editor");
  await page.locator(".conv-composer input[type=file]").setInputFiles({name:"retain.txt",mimeType:"text/plain",buffer:Buffer.from("inert fixture")});
  await chat.send();
  const notice = page.getByText("An empty chat was created, but no message was sent.", { exact: true });
  await expect(notice).toBeVisible();
  await page.getByRole("button", { name: "Open empty chat" }).click();
  await expect(page.getByText("Keep your unsent text and files here before opening the empty chat.", {exact:true})).toBeVisible();
  expect(emptyReads).toBe(0);
  await expect(chat.composer).toHaveValue("Text and file stay in the originating editor");
  await expect(page.getByText("retain.txt", {exact:true})).toBeVisible();
  await page.getByRole("button", { name: /remove.*retain|remove attachment/i }).click();
  await page.getByRole("button", { name: "Open empty chat" }).click();
  await expect.poll(() => emptyReads).toBe(1);
  await expect(notice).toBeVisible();
  await expect(chat.composer).toHaveValue("Text and file stay in the originating editor");
  expect(sent).toBe(0);
});

test("when cleanup cannot be confirmed, distinct source and destination copies stay unsent", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  let sent = 0;
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("a30_conv_draft_u_u1_new|clear|")) {
        const newer = { tick: Date.now() * 1000 + 100_000_000, writer: "fixture-second-editor", text: "Newer retained source" };
        save.call(this, "a30_conv_draft_u_u1_new|draft|fixture-second-editor", JSON.stringify(newer));
        throw new DOMException("fixture cleanup failed", "QuotaExceededError");
      }
      return save.call(this, key, value);
    };
  });
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "two-recoverable-copies" } } }) : route.fallback());
  await page.route("**/api/v1/conversations/two-recoverable-copies/messages", (route) => {
    if (route.request().method() === "POST") sent++;
    return route.fallback();
  });
  await chat.start();
  await chat.composer.fill("Original copied destination");
  await chat.send();
  const outcome = page.getByText("An empty chat was created, but no message was sent.", { exact: true });
  await expect(outcome).toBeVisible();
  await expect(page.getByText("Check the original draft and the new chat before retrying. Both may have a copy.", { exact: true })).toBeVisible();
  expect({ source: await persistedDraft(page,"u1","new"), destination: await persistedDraft(page,"u1","two-recoverable-copies") })
    .toEqual({ source: "Newer retained source", destination: "Original copied destination" });
  await page.getByRole("button", { name: "Review saved copies" }).click();
  const copies = page.getByRole("region", { name: "Review saved copies" });
  await expect(copies.getByText("Original draft", { exact: true })).toBeVisible();
  await expect(copies.getByText("Newer retained source", { exact: true })).toBeVisible();
  await expect(copies.getByText("New chat draft", { exact: true })).toBeVisible();
  await expect(copies.getByText("Original copied destination", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Open empty chat" }).click();
  await expect(page.getByText("Keep your unsent text and files here before opening the empty chat.", { exact: true })).toBeVisible();
  await expect(outcome).toBeVisible();
  expect(sent).toBe(0);
});

test("a completed send in one tab cannot remove another tab's newer draft", async ({ page, context }) => {
  const peer = await context.newPage();
  const a = await openSyntheticChats(page), b = await openSyntheticChats(peer);
  const dispatched = barrier(), finish = barrier();
  let count = 0;
  await page.route("**/api/v1/conversations/c1/messages", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    count++;
    dispatched.open();
    await finish.wait;
    return route.fallback();
  });
  await a.start();
  await b.start();
  await a.open("One");
  await b.open("One");
  await a.composer.fill("Sent from tab A once");
  await a.send();
  await dispatched.wait;
  await b.composer.fill("Newer text in tab B must remain unsent");
  await expect.poll(() => persistedDraft(page,"u1","c1")).toBe("Newer text in tab B must remain unsent");
  finish.open();
  await expect(page.getByText("Sent from tab A once", {exact:true})).toBeVisible();
  await expect(a.composer).toHaveValue("Newer text in tab B must remain unsent");
  await expect(b.composer).toHaveValue("Newer text in tab B must remain unsent");
  expect(await persistedDraft(page,"u1","c1")).toBe("Newer text in tab B must remain unsent");
  expect(count).toBe(1);
});


test("an acknowledged newer send does not reopen an older draft", async ({ page, context }) => {
  const peer = await context.newPage();
  const a = await openSyntheticChats(page), b = await openSyntheticChats(peer);
  let count = 0;
  await page.route("**/api/v1/conversations/c1/messages", (route) => {
    if (route.request().method() === "POST") count++;
    return route.fallback();
  });
  await a.start();
  await b.start();
  await a.open("One");
  await b.open("One");
  await b.composer.fill("Earlier tab text should not become an active draft again");
  await a.composer.fill("Newest draft sent exactly once");
  await a.send();
  await expect(page.getByRole("log").getByText("Newest draft sent exactly once", { exact: true })).toBeVisible();
  await expect(a.composer).toHaveValue("");
  await page.reload();
  await a.open("One");
  await expect(a.composer).toHaveValue("");
  const retained = await page.evaluate(() => Object.keys(localStorage).some((key) =>
    key.startsWith("a30_conv_draft_u_u1_c1|draft|") &&
    (localStorage.getItem(key) || "").includes("Earlier tab text should not become an active draft again")));
  expect(retained).toBe(true);
  expect(count).toBe(1);
});


test("an edit made before clicking Open remains in the original editor", async ({ page }) => {
  const a = await openSyntheticChats(page);
  let opened = 0;
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("a30_conv_draft_u_u1_pre-click-edit|draft|")) throw new Error("Fixture destination write failed");
      save.call(this, key, value);
    };
  });
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "pre-click-edit" } } }) : route.fallback());
  await page.route("**/api/v1/conversations/pre-click-edit/messages?*", (route) => {
    opened++;
    return route.fulfill({ json: { data: { items: [], prev_cursor: null } } });
  });
  await a.start();
  await a.composer.fill("Text from the unsent attempt");
  await a.send();
  const open = page.getByRole("button", { name: "Open empty chat" });
  await expect(open).toBeVisible();
  await a.composer.fill("Newer text typed before clicking Open");
  await expect.poll(() => persistedDraft(page, "u1", "new")).toBe("Newer text typed before clicking Open");
  await open.click();
  await expect(page.getByText("Keep your unsent text and files here before opening the empty chat.", { exact: true })).toBeVisible();
  await expect(open).toBeVisible();
  await expect(a.composer).toHaveValue("Newer text typed before clicking Open");
  expect(opened).toBe(0);
});

test("an unreadable destination draft cannot open a blank editor or dismiss recovery", async ({ page }) => {
  const a = await openSyntheticChats(page);
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    const read = Storage.prototype.getItem;
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("a30_conv_draft_u_u1_unread-destination|draft|")) throw new Error("Fixture destination write failed");
      save.call(this, key, value);
    };
    Storage.prototype.getItem = function (key) {
      if (key === "a30_conv_draft_u_u1_unread-destination") throw new Error("Fixture destination read failed");
      return read.call(this, key);
    };
  });
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "unread-destination" } } }) : route.fallback());
  await page.route("**/api/v1/conversations/unread-destination/messages?*", (route) => route.fulfill({ json: { data: { items: [], prev_cursor: null } } }));
  await a.start();
  await a.composer.fill("Verified original text; destination storage unreadable");
  await a.send();
  const open = page.getByRole("button", { name: "Open empty chat" });
  await expect(open).toBeVisible();
  await open.click();
  await expect(page.getByRole("alert")).toContainText("The draft save in the new chat could not be verified");
  await expect(open).toBeVisible();
  await expect(a.composer).toHaveValue("Verified original text; destination storage unreadable");
});

test("without Web Locks, a written but unverified cleanup retains recoverable text across reload", async ({ page }) => {
  const a = await openSyntheticChats(page);
  let posted = 0;
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "locks", { value: undefined });
    const save = Storage.prototype.setItem;
    const read = Storage.prototype.getItem;
    let failReadback = "";
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("a30_conv_draft_u_u1_new|clear|")) failReadback = key;
      save.call(this, key, value);
    };
    Storage.prototype.getItem = function (key) {
      if (key === failReadback) { failReadback = ""; throw new Error("Fixture transient readback failure"); }
      return read.call(this, key);
    };
  });
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "retained-after-reload" } } }) : route.fallback());
  await page.route("**/api/v1/conversations/retained-after-reload/messages", (route) => {
    if (route.request().method() === "POST") posted++;
    return route.fallback();
  });
  await a.start();
  expect(await page.evaluate(() => navigator.locks === undefined)).toBe(true);
  await a.composer.fill("Retained even after cleanup readback failed");
  await a.send();
  await expect(page.getByText("An empty chat was created, but no message was sent.", { exact: true })).toBeVisible();
  expect(await persistedDraft(page, "u1", "new")).toBeNull();
  await page.reload();
  const review = page.getByRole("button", { name: "Review saved copies" });
  await expect(review).toBeVisible();
  await review.click();
  await expect(page.getByRole("region", { name: "Review saved copies" }).getByText("Retained even after cleanup readback failed", { exact: true })).toHaveCount(2);
  expect(posted).toBe(0);
});


test("an interrupted attempt restores uncertainty and cannot implicitly resend", async ({ page }) => {
  const a = await openSyntheticChats(page);
  const dispatched = barrier(), finish = barrier();
  let posted = 0, reads = 0;
  await page.route("**/api/v1/conversations/unknown-delivery/messages?*", (route) => {
    reads++;
    return route.fulfill({ json: { data: { items: a.state.messages, prev_cursor: null } } });
  });
  await page.route("**/api/v1/conversations", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    a.state.conversations.push({ ...a.state.conversations[0]!, id: "unknown-delivery", title: "Pending fixture chat" });
    return route.fulfill({ status: 201, json: { data: { id: "unknown-delivery" } } });
  });
  await page.route("**/api/v1/conversations/unknown-delivery/messages", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    posted++;
    a.state.messages.push({ id: "accepted-before-response", content: "Delivery was still pending when the fixture reloaded",
      sender_type: "user", created_at: "2026-12-17T10:00:00Z" });
    dispatched.open();
    await finish.wait;
    await route.abort().catch(() => {});
  });
  await a.start();
  await a.composer.fill("Delivery was still pending when the fixture reloaded");
  await a.send();
  await dispatched.wait;
  await page.reload();
  finish.open();
  await expect(page.getByText("A new chat was created, but we could not verify whether the message was sent.", { exact: true })).toBeVisible();
  await expect(page.getByText("An empty chat was created, but no message was sent.", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Review saved copies" }).click();
  await expect(page.getByRole("region", { name: "Review saved copies" }).getByText("Delivery was still pending when the fixture reloaded", { exact: true })).toHaveCount(2);
  await page.getByRole("button", { name: "Open chat", exact: true }).click();
  await expect.poll(() => reads).toBe(1);
  await expect(page.getByRole("button", { name: "Back" }).getByText("Pending fixture chat", { exact: true })).toBeVisible();
  await expect(page.getByRole("log").getByText("Delivery was still pending when the fixture reloaded", { exact: true })).toHaveCount(1);
  await expect(page.getByText("A new chat was created, but we could not verify whether the message was sent.", { exact: true })).toBeVisible();
  expect(posted).toBe(1);
});


for (const haveLocks of [true, false]) {
  test(`two unknown outcomes stay recoverable after reload and dismissal (${haveLocks ? "with" : "without"} Web Locks)`, async ({ page, context }) => {
    const a = await openSyntheticChats(page);
    const destinationTab = await context.newPage();
    const secondary = await openSyntheticChats(destinationTab);
    secondary.state.conversations.push({ ...secondary.state.conversations[0]!, id: "queue-target-1", title: "Draft chat Queue destination" });
    if (!haveLocks) await destinationTab.addInitScript(() => Object.defineProperty(navigator, "locks", { value: undefined }));
    const destinationText = "Independent saved destination draft";
    let created = 0, posted = 0, expired = false;
    if (haveLocks) await page.route("**/api/v1/me", (route) => expired
      ? route.fulfill({ status: 401, json: { error: { code: "UNAUTHENTICATED" } } }) : route.fallback());
    await page.addInitScript((enableLocks) => {
      if (!enableLocks) Object.defineProperty(navigator, "locks", { value: undefined });
      else if (navigator.locks) {
        const request = navigator.locks.request;
        Object.defineProperty(navigator.locks, "request", { value: function (...args: unknown[]) {
          const callback = args[args.length - 1];
          if (typeof args[0] === "string" && args[0].startsWith("a30-draft-move:") && typeof callback === "function") {
            args[args.length - 1] = (lock: Lock | null) => {
              if (lock) sessionStorage.setItem("fixture-draft-move-locks", String(Number(sessionStorage.getItem("fixture-draft-move-locks")) + 1));
              return callback(lock);
            };
          }
          return Reflect.apply(request, this, args);
        } });
      }
      const save = Storage.prototype.setItem;
      Storage.prototype.setItem = function (key, value) {
        if (/^a30_conv_draft_u_u1_queue-target-[12]\|draft\|/.test(key)) throw new Error("Fixture target write failure");
        if (key.startsWith("a30_conv_draft_u_u1_new|recovery|p1|queue-target-") && JSON.parse(value).reason !== "pending") {
          throw new Error("Fixture could not save exact failure reason");
        }
        save.call(this, key, value);
      };
    }, haveLocks);
    await page.route("**/api/v1/conversations", (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      return route.fulfill({ status: 201, json: { data: { id: `queue-target-${++created}` } } });
    });
    for (const tab of [page, destinationTab]) await tab.route("**/api/v1/conversations/queue-target-*/messages*", (route) => {
      if (route.request().method() === "POST") posted++;
      return route.fallback();
    });
    const savedAttempts = () => page.evaluate(() => Object.keys(localStorage).filter((key) =>
      key.startsWith("a30_conv_draft_u_u1_new|recovery|p1|queue-target-")).sort().map((key) => localStorage.getItem(key)!));
    await a.start();
    expect(await page.evaluate(() => Boolean(navigator.locks))).toBe(haveLocks);
    await a.composer.fill("First independent attempt");
    await a.send();
    const definite = page.getByText("An empty chat was created, but no message was sent.", { exact: true });
    const unknown = page.getByText("A new chat was created, but we could not verify whether the message was sent.", { exact: true });
    await expect(definite).toBeVisible();
    await a.composer.fill("Second independent attempt");
    await a.send();
    await expect.poll(async () => (await savedAttempts()).length).toBe(2);
    await expect.poll(() => page.evaluate(() => Number(sessionStorage.getItem("fixture-draft-move-locks")))).toBe(haveLocks ? 2 : 0);
    const before = await savedAttempts();
    expect(before.map((raw) => { const r = JSON.parse(raw); return [r.id, r.reason, r.attempted.text]; })).toEqual([
      ["queue-target-1", "pending", "First independent attempt"], ["queue-target-2", "pending", "Second independent attempt"],
    ]);
    const destination = () => persistedDraft(page, "u1", "queue-target-1");
    expect(await destination()).toBeNull();
    await secondary.start();
    await secondary.open("Queue destination");
    await secondary.composer.fill(destinationText);
    await expect.poll(destination).toBe(destinationText);
    await destinationTab.close();
    await page.reload();
    await expect(unknown).toBeVisible();
    await expect(definite).toHaveCount(0);
    const queue = page.getByRole("list", { name: "Chat attempts to review" });
    const earlier = queue.getByRole("button", { name: "Attempt 2 Delivery unverified", exact: true });
    const newer = queue.getByRole("button", { name: "Attempt 1 Delivery unverified", exact: true });
    await expect(earlier).toBeVisible();
    await expect(newer).toBeVisible();
    await expect(page.getByText("Delivery details are unavailable. Check the saved copies and chat before retrying.", { exact: true })).toBeVisible();
    await earlier.click();
    await expect(earlier).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Review saved copies" }).click();
    const recovery = page.getByRole("region", { name: "Review saved copies" });
    await expect(recovery.getByText("Text saved for this attempt", { exact: true })).toBeVisible();
    await expect(recovery.getByText("First independent attempt", { exact: true })).toBeVisible();
    await expect(recovery.getByText(destinationText, { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Dismiss alert" }).click();
    await expect(unknown).toBeVisible();
    await expect(earlier).toHaveCount(0);
    await expect(page.getByText("Attempt 1 of 2", { exact: true })).toBeVisible();
    expect(await destination()).toBe(destinationText);
    await page.getByRole("button", { name: "Review saved copies" }).click();
    await expect(recovery.getByText("Second independent attempt", { exact: true })).toBeVisible();
    await expect(recovery.getByText("First independent attempt", { exact: true })).toHaveCount(0);
    await page.getByRole("button", { name: "Dismiss alert" }).click();
    await expect(unknown).toHaveCount(0);
    await page.getByRole("button", { name: "Review dismissed draft notices" }).click();
    await expect(unknown).toBeVisible();
    await expect(earlier).toBeVisible();
    await expect(newer).toBeVisible();
    expect(await savedAttempts()).toEqual(before);
    if (haveLocks) {
      expired = true;
      await page.evaluate(() => window.dispatchEvent(new CustomEvent("a30:session-expired")));
      await expect(page.locator(".login-card")).toBeVisible();
      await expect(unknown).toHaveCount(0);
      await expect(earlier).toHaveCount(0);
      expired = false;
      await page.getByLabel(/email/i).first().fill("qa@example.test");
      await page.locator('input[type="password"]').first().fill("synthetic-password-only");
      await page.locator('form button[type="submit"], form .btn-primary').first().click();
      await expect(unknown).toBeVisible();
      await expect(earlier).toBeVisible();
      await expect(newer).toBeVisible();
      expect(await savedAttempts()).toEqual(before);
    }
    expect(created).toBe(2);
    expect(posted).toBe(0);
    expect(await persistedDraft(page, "u1", "new")).toBe("Second independent attempt");
    expect(await destination()).toBe(destinationText);
    expect(await persistedDraft(page, "u1", "queue-target-2")).toBeNull();
  });
}


for (const interruption of ["local edit", "other tab edit", "attachment"] as const) {
  test(`opening a recovery chat pauses on ${interruption} after read starts`, async ({ page, context }) => {
    const a = await openSyntheticChats(page);
    const second = interruption === "other tab edit" ? await openSyntheticChats(await context.newPage()) : null;
    const opening = barrier(), finish = barrier();
    let posted = 0;
    await page.addInitScript(() => {
      const save = Storage.prototype.setItem;
      Storage.prototype.setItem = function (key, value) {
        if (key.startsWith("a30_conv_draft_u_u1_load-hold|draft|")) throw new Error("Fixture destination write failed");
        save.call(this, key, value);
      };
    });
    await page.route("**/api/v1/documents/upload", (route) => route.fulfill({ json: { data: { document_id: "hold-original", status: "ready" } } }));
    await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
      ? route.fulfill({ status: 201, json: { data: { id: "load-hold" } } }) : route.fallback());
    await page.route("**/api/v1/conversations/load-hold/messages*", async (route) => {
      if (route.request().method() === "POST") { posted++; return route.fallback(); }
      opening.open();
      await finish.wait;
      return route.fulfill({ json: { data: { items: [], prev_cursor: null } } });
    });
    await a.start();
    if (second) await second.start();
    await a.composer.fill("Attempted draft stays recoverable");
    await a.send();
    const open = page.getByRole("button", { name: "Open empty chat" });
    await expect(open).toBeVisible();
    await open.click();
    await opening.wait;
    if (interruption === "local edit") await a.composer.fill("Latest edit while loading");
    else if (second) await second.composer.fill("Latest edit in the second tab while loading");
    else await page.locator(".conv-composer input[type=file]").setInputFiles({ name: "during-load.txt", mimeType: "text/plain", buffer: Buffer.from("inert fixture") });
    finish.open();
    await expect(page.getByText("Keep your unsent text and files here before opening the empty chat.", { exact: true })).toBeVisible();
    await expect(open).toBeVisible();
    if (interruption === "attachment") await expect(page.getByText("during-load.txt", { exact: true })).toBeVisible();
    const localText = interruption === "local edit" ? "Latest edit while loading" : "Attempted draft stays recoverable";
    await expect(a.composer).toHaveValue(localText);
    expect(await persistedDraft(page, "u1", "new")).toBe(second ? "Latest edit in the second tab while loading" : localText);
    expect(posted).toBe(0);
  });
}

async function checkUnreadableRecoveryScan(page: Parameters<typeof openSyntheticChats>[0], mixed: boolean) {
  const a = await openSyntheticChats(page);
  let posted = 0;
  const unreadable = "a30_conv_draft_u_u1_new|recovery|p1|existing-unreadable";
  const readable = "a30_conv_draft_u_u1_new|recovery|p1|readable-fixture";
  await page.addInitScript((faultedKey) => {
    const save = Storage.prototype.setItem;
    const read = Storage.prototype.getItem;
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("a30_conv_draft_u_u1_existing-unreadable|draft|")) throw new Error("Fixture destination write failed");
      save.call(this, key, value);
    };
    Storage.prototype.getItem = function (key) {
      if (key === faultedKey && sessionStorage.getItem("block-record")) throw new Error("Fixture recovery read failed");
      return read.call(this, key);
    };
  }, unreadable);
  await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "existing-unreadable" } } }) : route.fallback());
  await page.route("**/api/v1/conversations/*/messages*", (route) => {
    if (route.request().method() === "POST") posted++;
    return route.fallback();
  });
  await a.start();
  await a.composer.fill("Existing readable draft before the scan failed");
  await a.send();
  const noSend = page.getByText("An empty chat was created, but no message was sent.", { exact: true });
  const unknown = page.getByText("A new chat was created, but we could not verify whether the message was sent.", { exact: true });
  await expect(noSend).toBeVisible();
  if (mixed) await page.evaluate(([unreadableKey, readableKey]) => {
    const raw = localStorage.getItem(unreadableKey);
    if (!raw) throw new Error("Missing original fixture record");
    const { attempted } = JSON.parse(raw);
    localStorage.setItem(readableKey, JSON.stringify({ id: "readable-fixture", reason: "pending", attempted }));
  }, [unreadable, readable]);
  // Named-property access captures stored bytes independently of the injected getItem failure.
  const stored = () => page.evaluate((keys) => keys.map((key) => localStorage[key] ?? null), [unreadable, readable]);
  const before = await stored();
  expect(JSON.parse(before[0]!).reason).toBe("destinationUncertain");
  if (mixed) expect(JSON.parse(before[1]!).reason).toBe("pending");
  else expect(before[1]).toBeNull();
  await page.evaluate(() => sessionStorage.setItem("block-record", "1"));
  await page.reload();
  const warning = page.getByText("We couldn't check all saved chat attempts. If a previous send was interrupted, check the chat before trying again.", { exact: true });
  await expect(warning).toBeVisible();
  await expect(noSend).toHaveCount(0);
  if (mixed) await expect(unknown).toBeVisible();
  else await expect(unknown).toHaveCount(0);
  const retry = page.getByRole("button", { name: "Check saved attempts" });
  await retry.click();
  await expect(warning).toBeVisible();
  if (mixed) await expect(unknown).toBeVisible();
  expect(await stored()).toEqual(before);
  expect(posted).toBe(0);
  await page.evaluate(() => sessionStorage.removeItem("block-record"));
  await retry.click();
  await expect(warning).toHaveCount(0);
  if (mixed) {
    const attempts = page.getByRole("list", { name: "Chat attempts to review" });
    await expect(attempts.getByRole("button", { name: /Delivery unverified/ })).toBeVisible();
    const verified = attempts.getByRole("button", { name: /No message sent/ });
    await expect(verified).toBeVisible();
    await verified.click();
  }
  await expect(noSend).toBeVisible();
  await page.getByRole("button", { name: "Review saved copies" }).click();
  await expect(page.getByRole("region", { name: "Review saved copies" }).getByText("Existing readable draft before the scan failed", { exact: true })).toBeVisible();
  expect(await stored()).toEqual(before);
  expect(posted).toBe(0);
}

test("an unreadable recovery record is not mistaken for an empty recovery list", async ({ page }) => {
  await checkUnreadableRecoveryScan(page, false);
});

test("keeps a readable recovery attempt visible while another is temporarily unreadable", async ({ page }) => {
  await checkUnreadableRecoveryScan(page, true);
});

test("an open second tab sees the new recovery notice without reload and dismissal preserves a destination edit", async ({ page, context }) => {
  const writerPage = await context.newPage();
  const reader = await openSyntheticChats(page), writer = await openSyntheticChats(writerPage);
  const destination = { ...reader.state.conversations[0]!, id: "cross-tab-recovery", title: "Draft chat Recovery destination" };
  reader.state.conversations.push(destination);
  writer.state.conversations.push(destination);
  let posted = 0;
  await writerPage.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("a30_conv_draft_u_u1_new|clear|")) throw new Error("Fixture source retirement failed");
      save.call(this, key, value);
    };
  });
  await writerPage.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 201, json: { data: { id: "cross-tab-recovery" } } }) : route.fallback());
  for (const tab of [page, writerPage]) await tab.route("**/api/v1/conversations/cross-tab-recovery/messages*", (route) => {
    if (route.request().method() === "POST") posted++;
    return route.fallback();
  });
  const notice = (tab: typeof page) => tab.getByText("An empty chat was created, but no message was sent.", { exact: true });
  await reader.start();
  await expect(page.getByRole("combobox", { name: "Active Project" })).toHaveValue("p1");
  await expect(notice(page)).toHaveCount(0);
  const originalDocument = await page.evaluate(() => performance.timeOrigin);
  await writer.start();
  await writer.composer.fill("Independent unsent source stays in the writing tab");
  await writer.send();
  await expect(notice(writerPage)).toBeVisible();
  await expect(notice(page)).toBeVisible();
  expect(await page.evaluate(() => performance.timeOrigin)).toBe(originalDocument);
  await reader.open("Recovery destination");
  await expect(reader.composer).toHaveValue("Independent unsent source stays in the writing tab");
  await reader.composer.fill("Independent destination draft typed in the open tab");
  const snapshot = () => page.evaluate(() => Object.keys(localStorage).filter((key) =>
    key.startsWith("a30_conv_draft_u_u1_cross-tab-recovery|draft|") ||
    key === "a30_conv_draft_u_u1_new|recovery|p1|cross-tab-recovery").sort().map((key) => [key, localStorage.getItem(key)]));
  const before = await snapshot();
  expect(before.some(([key, raw]) => key?.startsWith("a30_conv_draft_u_u1_cross-tab-recovery|draft|") &&
    raw && JSON.parse(raw).text === "Independent destination draft typed in the open tab")).toBe(true);
  await page.getByRole("button", { name: "Dismiss alert" }).click();
  await expect(notice(page)).toHaveCount(0);
  await expect(notice(writerPage)).toBeVisible();
  await expect(reader.composer).toHaveValue("Independent destination draft typed in the open tab");
  await page.getByRole("button", { name: "Review dismissed draft notices" }).click();
  await page.getByRole("button", { name: "Review saved copies" }).click();
  const saved = page.getByRole("region", { name: "Review saved copies" });
  await expect(saved.getByText("Independent destination draft typed in the open tab", { exact: true })).toBeVisible();
  await expect(saved.getByText("Independent unsent source stays in the writing tab", { exact: true })).toBeVisible();
  expect(await snapshot()).toEqual(before);
  expect(posted).toBe(0);
});

for (const background of [false, true]) {
  test(`a later copy-review read refusal stays explicit ${background ? "and recovers on a background scan" : "until manual retry"}`, async ({ page, context }) => {
    const a = await openSyntheticChats(page);
    let created = 0;
    const posted: string[] = [];
    const watchPosts = (tab: typeof page) => tab.route("**/api/v1/conversations/*/messages*", (route) => {
      if (route.request().method() === "POST") posted.push(new URL(route.request().url()).pathname);
      return route.fallback();
    });
    const restoredText = "Older text exists only in its saved attempt record";
    const scanWarning = "We couldn't check all saved chat attempts. If a previous send was interrupted, check the chat before trying again.";
    await page.addInitScript(() => {
      const read = Storage.prototype.getItem, save = Storage.prototype.setItem;
      Storage.prototype.setItem = function (key, value) {
        if (/^a30_conv_draft_u_u1_scan-review-[12]\|draft\|/.test(key)) throw new Error("Fixture destination write failed");
        if (key.startsWith("a30_conv_draft_u_u1_new|recovery|p1|scan-review-") && JSON.parse(value).reason !== "pending") {
          throw new Error("Fixture status update failed");
        }
        save.call(this, key, value);
      };
      Storage.prototype.getItem = function (key) {
        if (key === "a30_conv_draft_u_u1_new|recovery|p1|scan-review-1" && sessionStorage.getItem("blocked-scan-review")) {
          throw new Error("Fixture selected attempt is temporarily unreadable");
        }
        return read.call(this, key);
      };
    });
    await page.route("**/api/v1/conversations", (route) => route.request().method() === "POST"
      ? route.fulfill({ status: 201, json: { data: { id: `scan-review-${++created}` } } }) : route.fallback());
    await watchPosts(page);
    const fixtureRecords = () => page.evaluate(() => Object.keys(localStorage).filter((key) =>
      /^a30_conv_draft_u_u1_new\|recovery\|p1\|scan-review-[12]$/.test(key)).length);
    // Compare every record for this account, including draft/clear rows and the
    // recovery pointers. Named properties let the test see bytes even when
    // the app's getItem is deliberately faulted.
    const stored = () => page.evaluate(() => Object.keys(localStorage).filter((key) =>
      key.startsWith("a30_conv_draft_u_u1_")).sort().map((key) => [key, localStorage[key] ?? null]));
    await a.start();
    await a.composer.fill(restoredText);
    await a.send();
    await expect(page.getByText("An empty chat was created, but no message was sent.", { exact: true })).toBeVisible();
    await a.composer.fill("Latest readable original and second attempt");
    await a.send();
    await expect.poll(fixtureRecords).toBe(2);
    const before = await stored();
    await page.reload();
    const attempts = page.getByRole("list", { name: "Chat attempts to review" });
    const older = attempts.getByRole("button", { name: "Attempt 2 Delivery unverified", exact: true });
    const newer = attempts.getByRole("button", { name: "Attempt 1 Delivery unverified", exact: true });
    await expect(older).toBeVisible();
    await expect(newer).toBeVisible();
    await older.click();
    // Begin instrumentation before the first attempted copy review, rather
    // than after the warning is already rendered or after the peer event.
    await page.evaluate(({ warningText, savedText, id }) => {
      const state = { writes: 0, deletes: 0, inconsistent: false, selectionChanged: false, incompleteFrames: 0, recoveredFrames: 0 };
      const instrumented = window as typeof window & { fixtureRecoveryRender?: typeof state };
      instrumented.fixtureRecoveryRender = state;
      const write = Storage.prototype.setItem, remove = Storage.prototype.removeItem, clear = Storage.prototype.clear;
      Storage.prototype.setItem = function (key, value) {
        if (this === localStorage) state.writes++;
        write.call(this, key, value);
      };
      Storage.prototype.removeItem = function (key) {
        if (this === localStorage) state.deletes++;
        remove.call(this, key);
      };
      Storage.prototype.clear = function () {
        if (this === localStorage) state.deletes++;
        clear.call(this);
      };
      const main = document.querySelector("main")!;
      const observer = new MutationObserver((mutations) => {
        const selected = Array.from(main.querySelectorAll<HTMLElement>('[data-recovery-attempt][aria-pressed="true"]'));
        const toggled = mutations.some((change) => change.type === "attributes" && change.oldValue === "true" &&
          (change.target as HTMLElement).dataset.recoveryAttempt === id);
        if (selected.length !== 1 || selected[0]?.dataset.recoveryAttempt !== id || toggled) state.selectionChanged = true;
        const preview = main.querySelector(".draft-copy-review");
        if (!preview) {
          if (state.incompleteFrames || state.recoveredFrames) state.inconsistent = true;
          return;
        }
        const hasWarning = main.textContent?.includes(warningText) === true;
        const hasRetry = Array.from(main.querySelectorAll("button")).some((button) => button.textContent?.trim() === "Check saved attempts");
        const hasCopy = Array.from(preview.querySelectorAll("p")).some((p) => p.textContent === savedText);
        // Both directions matter: do not remove either control too early, and
        // do not display recovered text while either incomplete control lingers.
        if (hasWarning !== !hasCopy || hasRetry !== !hasCopy) state.inconsistent = true;
        if (hasCopy) state.recoveredFrames++;
        else state.incompleteFrames++;
      });
      observer.observe(main, { childList: true, subtree: true, characterData: true, attributes: true,
        attributeFilter: ["aria-pressed"], attributeOldValue: true });
    }, { warningText: scanWarning, savedText: restoredText, id: "scan-review-1" });
    await page.evaluate(() => sessionStorage.setItem("blocked-scan-review", "1"));
    await page.getByRole("button", { name: "Review saved copies" }).click();
    const warning = page.getByText(scanWarning, { exact: true });
    const retry = page.getByRole("button", { name: "Check saved attempts" });
    const copies = page.getByRole("region", { name: "Review saved copies" });
    await expect(warning).toBeVisible();
    await expect(retry).toBeVisible();
    await expect(older).toHaveAttribute("aria-pressed", "true");
    await expect(newer).toBeVisible();
    await expect(copies.getByText("Older text exists only in its saved attempt record", { exact: true })).toHaveCount(0);
    await expect(copies.getByText("Latest readable original and second attempt", { exact: true })).toBeVisible();
    await page.evaluate(() => sessionStorage.removeItem("blocked-scan-review"));
    let expected = before;
    if (background) {
      const peer = await context.newPage();
      const peerChat = await openSyntheticChats(peer);
      await watchPosts(peer);
      await peerChat.start();
      await expect(peer.getByRole("combobox", { name: "Active Project" })).toHaveValue("p1");
      const newRecord = await peer.evaluate(() => {
        const prefix = "a30_conv_draft_u_u1_new|recovery|p1|";
        const previous = localStorage.getItem(`${prefix}scan-review-2`);
        if (!previous) throw new Error("Missing second synthetic attempt");
        const key = `${prefix}scan-review-background`;
        const value = JSON.stringify({ ...JSON.parse(previous), id: "scan-review-background", reason: "sourceChanged" });
        localStorage.setItem(key, value);
        return [key, value];
      });
      expected = [...before, newRecord].sort(([left], [right]) => left! < right! ? -1 : left! > right! ? 1 : 0);
      await expect(attempts.locator('[data-recovery-attempt="scan-review-background"]')).toBeVisible();
      await expect(copies.getByText(restoredText, { exact: true })).toBeVisible();
      await expect(warning).toHaveCount(0);
      await expect(retry).toHaveCount(0);
      await expect(attempts.locator('[data-recovery-attempt="scan-review-1"]')).toHaveAttribute("aria-pressed", "true");
    } else {
      await retry.click();
      await expect(warning).toHaveCount(0);
      await expect(copies.getByText(restoredText, { exact: true })).toBeVisible();
    }
    const metrics = await page.evaluate(() => (window as typeof window & {
      fixtureRecoveryRender?: { writes: number; deletes: number; inconsistent: boolean; selectionChanged: boolean; incompleteFrames: number; recoveredFrames: number };
    }).fixtureRecoveryRender);
    expect(metrics).toMatchObject({ writes: 0, deletes: 0, inconsistent: false, selectionChanged: false });
    expect(metrics!.incompleteFrames).toBeGreaterThan(0);
    expect(metrics!.recoveredFrames).toBeGreaterThan(0);
    expect(await stored()).toEqual(expected);
    expect(posted).toEqual([]);
  });
}

test("a queued draft move acquires the real same-origin lock before a later waiter", async ({ page, context }) => {
  const sendingPage = await context.newPage();
  const owner = await openSyntheticChats(page), sending = await openSyntheticChats(sendingPage);
  const allowResponse = barrier(), requestStarted = barrier();
  let posts = 0;
  const lockName = "a30-draft-move:u1";
  const target = "native-lock-queue-target";
  const text = "Draft moved only when its native lock was granted";
  await sendingPage.route("**/api/v1/conversations", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    sending.state.conversations.push({ ...sending.state.conversations[0]!, id: target, title: "Native lock queue chat" });
    return route.fulfill({ status: 201, json: { data: { id: target } } });
  });
  await sendingPage.route("**/api/v1/conversations/native-lock-queue-target/messages*", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    posts++;
    requestStarted.open();
    await allowResponse.wait;
    return route.fallback();
  });
  await owner.start();
  await sending.start();
  await expect(page.getByRole("combobox", { name: "Active Project" })).toHaveValue("p1");
  await expect(sendingPage.getByRole("combobox", { name: "Active Project" })).toHaveValue("p1");
  expect(await page.evaluate(() => typeof navigator.locks?.query === "function")).toBe(true);
  expect(await sendingPage.evaluate(() => typeof navigator.locks?.request === "function")).toBe(true);
  await page.evaluate((name) => new Promise<void>((ready) => {
    const held = new Promise<void>((release) => window.addEventListener("fixture-release-native-lock", () => release(), { once: true }));
    void navigator.locks.request(name, async () => { ready(); await held; });
  }), lockName);
  const pending = () => page.evaluate(async (name) => (await navigator.locks.query()).pending?.filter((lock) => lock.name === name).length, lockName);
  try {
    await sending.composer.fill(text);
    await sending.send();
    await expect.poll(pending).toBe(1);
    await page.evaluate(({ name, chat }) => {
      void navigator.locks.request(name, () => {
        const prefix = `a30_conv_draft_u_u1_${chat}|draft|`;
        const row = Object.keys(localStorage).find((key) => key.startsWith(prefix));
        sessionStorage.setItem("fixture-later-lock-observation", row ? JSON.parse(localStorage.getItem(row)!).text : "missing");
      });
    }, { name: lockName, chat: target });
    await expect.poll(pending).toBe(2);
    expect(await persistedDraft(page, "u1", target)).toBeNull();
    expect(posts).toBe(0);
    await page.evaluate(() => window.dispatchEvent(new Event("fixture-release-native-lock")));
    await expect.poll(() => page.evaluate(() => sessionStorage.getItem("fixture-later-lock-observation"))).toBe(text);
    await requestStarted.wait;
    allowResponse.open();
    await expect(sendingPage.getByRole("log").getByText(text, { exact: true })).toBeVisible();
    await expect(sending.composer).toHaveValue("");
    expect(posts).toBe(1);
  } finally {
    await page.evaluate(() => window.dispatchEvent(new Event("fixture-release-native-lock"))).catch(() => {});
    allowResponse.open();
  }
});

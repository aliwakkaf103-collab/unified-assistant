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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c2"))).toBeNull();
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c2"))).toBe("Other editor only");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c1"))).toBe("Last valid text before expiry");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u2_c1"))).toBeNull();
  held.open();
  await a.open("One");
  await expect(a.composer).toHaveValue("");
  await a.composer.fill("Only B's synthetic draft");
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u2_c1"))).toBe("Only B's synthetic draft");
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c1"))).toBeNull();
});

test("restoring a parked page hides the old editor until fresh same-account identity and draft", async ({ page, context }) => {
  const writer = await context.newPage();
  const chat = await openSyntheticChats(page);
  await openSyntheticChats(writer);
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
  await writer.goto("/");
  await writer.evaluate(() => {
    localStorage.setItem("a30_conv_draft_u_u1_c1", "Newest verified saved draft");
  });
  delayMe = true;
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })));
  await revalidating.wait;
  await expect(chat.composer).toHaveCount(0);
  release.open();
  await chat.open("One");
  await expect(chat.composer).toHaveValue("Newest verified saved draft");
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c1"))).toBe("Newest verified saved draft");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c1"))).toBe("Newer same-chat draft");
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
  const slots = await page.evaluate(() => ({
    temp: localStorage.getItem("a30_conv_draft_u_u1_new"),
    assigned: localStorage.getItem("a30_conv_draft_u_u1_assigned-c3"),
  }));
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
    return localStorage.getItem("a30_conv_draft_u_u1_c1");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c2"))).toBe("Keep this unrelated text");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_new"))).toBeNull();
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u2_c1"))).toBeNull();
});

test("a rejected destination draft write preserves the source and identifies the empty chat", async ({ page }) => {
  const chat = await openSyntheticChats(page);
  const messagePosts: string[] = [];
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key === "a30_conv_draft_u_u1_empty-c3") throw new DOMException("fixture quota", "QuotaExceededError");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_new"))).toBe("Unsent draft must survive a quota error");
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
  expect(await page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_c1"))).toBe("Last edit before another tab expired the session");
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
  await openSyntheticChats(writer);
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
  await writer.goto("/");
  await chat.composer.fill("First tab unsent draft");
  await chat.send();
  await created.wait;
  await writer.evaluate(() => localStorage.setItem("a30_conv_draft_u_u1_destination-c3", "Independently saved newer draft"));
  await expect.poll(() => page.evaluate(() => localStorage.getItem("a30_conv_draft_u_u1_destination-c3"))).toBe("Independently saved newer draft");
  finish.open();
  await expect(page.getByText("An empty chat was created, but no message was sent.", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => ({
    temp: localStorage.getItem("a30_conv_draft_u_u1_new"),
    target: localStorage.getItem("a30_conv_draft_u_u1_destination-c3"),
  }))).toEqual({ temp: "First tab unsent draft", target: "Independently saved newer draft" });
  expect(messagePosts).toEqual([]);
});

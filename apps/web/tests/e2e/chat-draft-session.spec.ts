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

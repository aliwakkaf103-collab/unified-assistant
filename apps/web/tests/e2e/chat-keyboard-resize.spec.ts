import { expect, test, type Page } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

// The soft keyboard shrinks the WebView (innerHeight / visualViewport). Simulated by resizing 393x751 -> 393x400.
test.use({ viewport: { width: 393, height: 751 }, hasTouch: true, isMobile: true });

function many(n: number) {
  return Array.from({ length: n }, (_, i) => ({
    id: `m${i + 1}`, sender_type: i % 2 ? "agent" : "user",
    content: i === n - 1 ? "last message here" : `message ${i + 1} some longer text to fill the row and wrap a little`,
    created_at: "2026-12-04T09:00:00Z",
  }));
}

async function openChat(page: Page) {
  const state = newMockState({
    authenticated: true,
    conversations: [{ id: "c1", title: "Chat one", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "hi" }],
    messages: many(40),
  });
  await page.addInitScript(() => { document.cookie = "a30_session_hint=1; Path=/"; localStorage.setItem("ai_pref_lang", "en"); });
  await installMockApi(page, state);
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => (document.querySelectorAll(".bottom-tabs .tab")[2] as HTMLElement).click());
  await page.getByRole("button", { name: "Back" }).dispatchEvent("click");
  await page.locator(".conv-row-btn").first().dispatchEvent("click");
  await expect(page.getByText("last message here")).toBeVisible();
  await page.waitForTimeout(600);
}

const geo = (page: Page) => page.evaluate(() => {
  const L = document.querySelector(".conv-messages") as HTMLElement;
  const c = document.querySelector(".conv-composer")!.getBoundingClientRect();
  const send = [...document.querySelectorAll(".conv-composer button")].pop()!.getBoundingClientRect();
  const last = [...L.querySelectorAll(".msg")].pop()!.getBoundingClientRect();
  return { ih: innerHeight, gap: L.scrollHeight - L.clientHeight - L.scrollTop, canScroll: L.scrollHeight > L.clientHeight, compTop: c.top, compBottom: c.bottom, sendBottom: send.bottom, sendTop: send.top, lastBottom: last.bottom, logBottom: L.getBoundingClientRect().bottom };
});

test("keyboard open: composer and Send stay in view, thread scrolls, last message pinned; keyboard closed: still pinned", async ({ page }) => {
  await openChat(page);
  await page.setViewportSize({ width: 393, height: 400 });
  await page.waitForTimeout(800);
  const open = await geo(page);
  expect(open.compBottom).toBeLessThanOrEqual(open.ih + 1);
  expect(open.sendBottom).toBeLessThanOrEqual(open.ih + 1);
  expect(open.sendTop).toBeGreaterThanOrEqual(0);
  expect(open.canScroll).toBe(true);
  expect(open.gap).toBeLessThanOrEqual(2); // still pinned to the last message after the resize
  expect(open.lastBottom).toBeLessThanOrEqual(open.logBottom + 1);
  await page.screenshot({ path: "test-results/kbd-open.png" });

  await page.getByPlaceholder(/type your message/i).fill("hello after keyboard");
  await page.locator(".conv-composer button").last().click();
  await expect(page.getByText("hello after keyboard").first()).toBeVisible();
  await page.waitForTimeout(800);
  const sent = await geo(page);
  expect(sent.gap).toBeLessThanOrEqual(2);

  await page.setViewportSize({ width: 393, height: 751 }); // keyboard closes
  await page.waitForTimeout(800);
  const closed = await geo(page);
  expect(closed.compBottom).toBeLessThanOrEqual(closed.ih + 1);
  expect(closed.gap).toBeLessThanOrEqual(2);
  expect(closed.lastBottom).toBeLessThanOrEqual(closed.logBottom + 1);
  await page.screenshot({ path: "test-results/kbd-closed.png" });
});

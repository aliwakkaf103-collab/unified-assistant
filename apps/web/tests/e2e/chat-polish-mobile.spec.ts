import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

test.use({ viewport: { width: 393, height: 751 }, hasTouch: true, isMobile: true });

async function boot(page: import("@playwright/test").Page) {
  const state = newMockState({
    authenticated: true,
    conversations: [{ id: "c1", title: "Chat one", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "hi" }],
    messages: [{ id: "m1", sender_type: "agent", content: "hello", created_at: "2026-12-04T09:00:00Z" }],
  });
  await page.addInitScript(() => { document.cookie = "a30_session_hint=1; Path=/"; localStorage.setItem("ai_pref_lang", "en"); });
  await installMockApi(page, state);
  await page.goto("/");
  await page.waitForLoadState("networkidle");
}

test("in-conversation search lives in the overflow menu and opens the search box", async ({ page }) => {
  await boot(page);
  await page.evaluate(() => (document.querySelectorAll(".bottom-tabs .tab")[2] as HTMLElement).click());
  await page.getByRole("button", { name: "Back" }).dispatchEvent("click");
  await page.locator(".conv-row-btn").first().dispatchEvent("click");
  // Ali (2026-12-05): no search button in the header; it is an overflow menu item.
  await expect(page.getByRole("button", { name: "Search in conversation" })).toHaveCount(0);
  await page.getByRole("button", { name: "More conversation actions" }).click();
  const item = page.getByRole("menuitem", { name: "Search in conversation" });
  await expect(item).toBeVisible();
  await item.click();
  await expect(page.locator(".conv-chat-search")).toBeVisible();
  await page.screenshot({ path: "test-results/chat-search-icon.png" });
});

test("Remember bubble is hidden while the mobile drawer is open", async ({ page }) => {
  await boot(page);
  await expect(page.locator(".w8-fab")).toBeVisible();
  await page.getByRole("button", { name: "Menu", exact: true }).first().click();
  await expect(page.locator("aside.sidebar.drawer-open")).toBeVisible();
  await expect(page.locator(".w8-fab")).toBeHidden();
  await page.screenshot({ path: "test-results/drawer-no-fab.png" });
});

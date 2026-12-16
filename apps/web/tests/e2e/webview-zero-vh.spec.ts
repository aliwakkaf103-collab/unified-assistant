import { expect, test, type Page } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

// Android WebView shell (Chrome 83): CSS vh units can resolve to 0 while window.innerHeight is right,
// which collapsed the immersive chat shell to height 0 (composer pinned at the top, blank body).
// Simulate it by rewriting every Nvh/Ndvh token in served source to 0px; layout must not depend on vh.
async function zeroVhUnits(page: Page) {
  await page.route(/\/src\/.*\.(css|tsx?)(\?.*)?$/, async (route) => {
    const res = await route.fetch();
    const text = (await res.text()).replace(/(\d+(?:\.\d+)?)d?vh\b/g, "0px");
    await route.fulfill({ response: res, body: text });
  });
}

test.use({ viewport: { width: 393, height: 751 }, hasTouch: true, isMobile: true });

test("chat shell fills the screen and the composer sits at the bottom when vh resolves to 0", async ({ page }) => {
  await zeroVhUnits(page);
  const state = newMockState({
    authenticated: true,
    conversations: [{ id: "c1", title: "Chat one", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "hi" }],
    messages: Array.from({ length: 30 }, (_, i) => ({ id: `m${i + 1}`, sender_type: i % 2 ? "agent" : "user", content: `message ${i + 1}`, created_at: "2026-12-04T09:00:00Z" })),
  });
  await page.addInitScript(() => { document.cookie = "a30_session_hint=1; Path=/"; localStorage.setItem("ai_pref_lang", "en"); });
  await installMockApi(page, state);
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => (document.querySelectorAll(".bottom-tabs .tab")[2] as HTMLElement).click());
  await expect(page.locator(".app-shell.chat-immersive")).toBeVisible();
  await page.waitForTimeout(500);
  const m = await page.evaluate(() => {
    const r = (s: string) => document.querySelector(s)!.getBoundingClientRect();
    return { ih: innerHeight, shell: r(".app-shell").height, comp: r(".conv-composer"), msgs: r(".conv-messages").height };
  });
  expect(m.shell).toBeGreaterThan(m.ih - 2);
  expect(m.comp.bottom).toBeLessThanOrEqual(m.ih + 1);
  expect(m.comp.top).toBeGreaterThan(m.ih * 0.6);
  expect(m.msgs).toBeGreaterThan(m.ih * 0.4);
});

test("login card is vertically centred when vh resolves to 0", async ({ page }) => {
  await zeroVhUnits(page);
  await page.addInitScript(() => localStorage.setItem("ai_pref_lang", "en"));
  await installMockApi(page, newMockState());
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  const main = await page.locator("main").first().boundingBox();
  expect(main!.height).toBeGreaterThan(751 - 2);
});

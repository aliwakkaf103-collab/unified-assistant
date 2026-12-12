import { expect, test, type Page } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

// Same Android WebView simulation as webview-zero-vh.spec.ts: every Nvh/Ndvh token in served source is 0px.
async function zeroVhUnits(page: Page) {
  await page.route(/\/src\/.*\.(css|tsx?)(\?.*)?$/, async (route) => {
    const res = await route.fetch();
    await route.fulfill({ response: res, body: (await res.text()).replace(/(\d+(?:\.\d+)?)d?vh\b/g, "0px") });
  });
}

// 1x1 transparent PNG
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");

test.use({ viewport: { width: 393, height: 751 }, hasTouch: true, isMobile: true });

async function boot(page: Page, withImage = false) {
  await zeroVhUnits(page);
  const state = newMockState({
    authenticated: true,
    conversations: [{ id: "c1", title: "Chat one", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "hi" }],
    messages: [{
      id: "m1", sender_type: "user", content: "see photo", created_at: "2026-12-04T09:00:00Z",
      attachments: withImage ? [{ type: "image", attachment_id: "a1", filename: "photo.png", mime_type: "image/png" }] : [],
    }],
  });
  await page.addInitScript(() => { document.cookie = "a30_session_hint=1; Path=/"; localStorage.setItem("ai_pref_lang", "en"); });
  await installMockApi(page, state);
  await page.route("**/api/v1/chat/attachments/**", (route) => route.fulfill({ status: 200, contentType: "image/png", body: PNG }));
  await page.goto("/");
  await page.waitForLoadState("networkidle");
}

test("command palette list has height and visible rows when vh resolves to 0", async ({ page }) => {
  await boot(page);
  await page.keyboard.press("Control+k");
  const list = page.locator(".w8-palette-list");
  await expect(list).toBeVisible();
  const box = await list.boundingBox();
  expect(box!.height).toBeGreaterThan(40);
  const first = await page.locator(".w8-palette-item").first().boundingBox();
  expect(first!.y).toBeGreaterThanOrEqual(0);
  expect(first!.y + first!.height).toBeLessThanOrEqual(751);
  await page.screenshot({ path: "test-results/zero-vh-palette.png" });
});

test("sidebar drawer spans the screen height and its backdrop covers the page when vh resolves to 0", async ({ page }) => {
  await boot(page);
  await page.getByRole("button", { name: "Menu", exact: true }).first().click();
  const drawer = page.locator("aside.sidebar.drawer-open");
  await expect(drawer).toBeVisible();
  await page.waitForTimeout(400);
  const d = await drawer.boundingBox();
  expect(d!.height).toBeGreaterThan(751 - 2);
  const bd = await page.getByTestId("drawer-backdrop").boundingBox();
  expect(bd!.width).toBeGreaterThan(393 - 2);
  expect(bd!.height).toBeGreaterThan(751 - 2);
  await page.screenshot({ path: "test-results/zero-vh-drawer.png" });
});

test("image lightbox shows the image inside the viewport when vh resolves to 0", async ({ page }) => {
  await boot(page, true);
  await page.evaluate(() => (document.querySelectorAll(".bottom-tabs .tab")[2] as HTMLElement).click());
  await page.getByRole("button", { name: "Back" }).click();
  await page.locator(".conv-row-btn").first().dispatchEvent("click");
  await page.getByRole("button", { name: "View image" }).dispatchEvent("click");
  const img = page.locator(".lightbox-img");
  await expect(img).toBeVisible();
  const b = await img.boundingBox();
  expect(b!.width).toBeGreaterThan(0);
  expect(b!.height).toBeGreaterThan(0);
  expect(b!.y).toBeGreaterThanOrEqual(0);
  expect(b!.y + b!.height).toBeLessThanOrEqual(751);
  const bd = await page.locator(".lightbox-backdrop").boundingBox();
  expect(bd!.height).toBeGreaterThan(751 - 2);
  await page.screenshot({ path: "test-results/zero-vh-lightbox.png" });
});

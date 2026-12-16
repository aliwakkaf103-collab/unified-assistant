import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

// Soft keyboard open / tiny WebView: the visible height can drop under ~250px. The composer must
// stay inside the viewport (it used to be clipped below main-content, and focus scrolled it to the top).
for (const height of [200, 260, 340]) {
  test.describe(`short viewport ${height}px`, () => {
    test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

    test(`composer stays visible, no clipped panel (${height}px)`, async ({ page }) => {
      const state = newMockState({
        authenticated: true,
        conversations: [{ id: "c1", title: "محادثة قصيرة", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0 }],
        messages: [{ id: "m1", sender_type: "agent", content: "مرحبا", created_at: "2026-12-04T09:00:00Z" }],
      });
      await page.addInitScript(() => document.cookie = "a30_session_hint=1; Path=/");
      await installMockApi(page, state);
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      const burger = page.getByRole("button", { name: "القائمة", exact: true });
      if (await burger.isVisible()) await burger.click();
      await page.getByRole("button", { name: "سجل المحادثات" }).first().click(); // expands the nested group
      await page.getByRole("button", { name: "عرض المزيد" }).click(); // unfolds the full list inline
      await page.getByText("محادثة قصيرة").first().click();
      await expect(page.getByText("مرحبا")).toBeVisible();
      await page.waitForTimeout(300);
      await page.setViewportSize({ width: 390, height }); // the soft keyboard opens
      await page.waitForTimeout(500);

      const ta = page.locator("textarea.conv-input");
      await ta.focus();
      await page.waitForTimeout(200);
      const box = await ta.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.y).toBeGreaterThanOrEqual(0);
      expect(box!.y + box!.height).toBeLessThanOrEqual(height + 1);
      const mainScroll = await page.evaluate(() => (document.querySelector(".main-content") as HTMLElement).scrollTop);
      expect(mainScroll).toBe(0);
      const send = await page.getByRole("button", { name: "إرسال" }).boundingBox();
      expect(send!.y + send!.height).toBeLessThanOrEqual(height + 1);
    });
  });
}

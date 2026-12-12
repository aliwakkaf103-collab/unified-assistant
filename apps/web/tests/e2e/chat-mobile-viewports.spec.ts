import { expect, test, type Page } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

const VIEWPORTS = [
  { name: "360x640", width: 360, height: 640 },
  { name: "390x844", width: 390, height: 844 },
  { name: "412x915", width: 412, height: 915 },
];

function manyMessages(n: number, lastIsUser: boolean) {
  const out: Record<string, unknown>[] = [];
  for (let i = 1; i <= n; i++) {
    out.push({
      id: `m${i}`,
      sender_type: i === n ? (lastIsUser ? "user" : "agent") : i % 2 ? "user" : "agent",
      content: i === n ? "آخر رسالة في المحادثة" : `رسالة رقم ${i} ` + "نص طويل نوعا ما لملء السطر ".repeat((i % 3) + 1),
      created_at: `2026-12-04T09:${String(i % 60).padStart(2, "0")}:00Z`,
    });
  }
  return out;
}

async function openLongChat(page: Page, lastIsUser: boolean) {
  const state = newMockState({
    authenticated: true,
    conversations: [{ id: "c1", title: "محادثة طويلة", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0 }],
    messages: manyMessages(40, lastIsUser),
  });
  await page.addInitScript(() => document.cookie = "a30_session_hint=1; Path=/");
  await installMockApi(page, state);
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  const burger = page.getByRole("button", { name: "القائمة", exact: true });
  if (await burger.isVisible()) await burger.click();
  await page.getByRole("button", { name: "سجل المحادثات" }).first().click(); // expands the nested group
  await page.getByRole("button", { name: "عرض المزيد" }).click(); // unfolds the full list inline
  await page.getByText("محادثة طويلة").first().click();
  await expect(page.getByText("آخر رسالة في المحادثة")).toBeVisible();
  await page.waitForTimeout(700);
  return state;
}

for (const vp of VIEWPORTS) {
  test.describe(`AR chat at ${vp.name}`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height }, hasTouch: true, isMobile: true });

    test("compact header, no horizontal overflow, last message clear of the Remember bubble", async ({ page }, info) => {
      await openLongChat(page, true);
      await page.screenshot({ path: info.outputPath(`chat-${vp.name}.png`) });
      const g = await page.evaluate(() => {
        const r = (el: Element | null) => (el ? el.getBoundingClientRect() : null);
        const header = r(document.querySelector(".conv-header"));
        const log = document.querySelector(".conv-messages") as HTMLElement;
        const msgs = Array.from(log.querySelectorAll(".msg"));
        const last = msgs[msgs.length - 1];
        const fab = r(document.querySelector(".w8-fab"));
        const parts = Array.from(last.querySelectorAll(".msg-text, .msg-who, .msg-time")).map((e) => e.getBoundingClientRect());
        return {
          vw: window.innerWidth,
          docOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
          headerH: header!.height,
          logH: log.clientHeight,
          gap: log.scrollHeight - log.clientHeight - log.scrollTop,
          visibleIcons: Array.from(document.querySelectorAll(".conv-header .icon-btn")).filter((e) => (e as HTMLElement).offsetParent !== null).map((e) => e.getAttribute("aria-label")),
          fab: fab && { l: fab.left, r: fab.right, t: fab.top, b: fab.bottom },
          parts: parts.map((p) => ({ l: p.left, r: p.right, t: p.top, b: p.bottom })),
          composerTop: r(document.querySelector("textarea.conv-input"))!.top,
        };
      });
      expect(g.docOverflow).toBe(false);
      expect(g.gap).toBeLessThanOrEqual(2); // scrolled to the bottom
      // Ali (2026-12-05): header keeps only the title/back control and the overflow trigger.
      expect(g.visibleIcons).toEqual(["المزيد من خيارات المحادثة"]);
      expect(g.headerH).toBeLessThanOrEqual(120);
      // Not covered: no part of the last message (text, sender, time) overlaps the floating bubble.
      for (const p of g.parts) {
        const overlap = !(g.fab!.r < p.l || g.fab!.l > p.r || g.fab!.b < p.t || g.fab!.t > p.b);
        expect(overlap, `fab overlaps a part of the last message ${JSON.stringify(p)} fab ${JSON.stringify(g.fab)}`).toBe(false);
      }
      // Composer below the thread.
      expect(g.composerTop).toBeGreaterThan(vp.height * 0.6);
    });

    test("overflow menu: search + share group, 44px targets, closes on Escape", async ({ page }, info) => {
      await openLongChat(page, false);
      const trigger = page.getByRole("button", { name: "المزيد من خيارات المحادثة" });
      await trigger.click();
      const menu = page.getByRole("menu");
      await expect(menu).toBeVisible();
      await page.screenshot({ path: info.outputPath(`chat-menu-${vp.name}.png`) });
      // Top level: search, rename, and the Share group (Ali 2026-12-05).
      await expect(menu.getByRole("menuitem")).toHaveText(["بحث في المحادثة", "تعديل العنوان", "مشاركة"]);
      // Share unfolds the output actions as a sub-list.
      await menu.getByRole("menuitem", { name: "مشاركة" }).click();
      const items = menu.getByRole("menuitem");
      await expect(items).toHaveText(["رجوع", "نسخ المحادثة", "تنزيل المحادثة", "تصدير المحادثة (Markdown)", "تصدير المحادثة (JSON)", "حوّل هذا إلى مهارة"]);
      await page.screenshot({ path: info.outputPath(`chat-menu-share-${vp.name}.png`) });
      const box = await menu.boundingBox();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(vp.width);
      for (let i = 0; i < (await items.count()); i++) expect((await items.nth(i).boundingBox())!.height).toBeGreaterThanOrEqual(44);
      await page.keyboard.press("Escape");
      await expect(menu).toHaveCount(0);
      await expect(trigger).toBeFocused();
    });

    test("overflow: rename opens the rename field", async ({ page }) => {
      await openLongChat(page, false);
      await page.getByRole("button", { name: "المزيد من خيارات المحادثة" }).click();
      await page.getByRole("menuitem", { name: /تعديل العنوان/ }).click();
      await expect(page.getByRole("textbox", { name: "تعديل العنوان" })).toBeVisible();
    });
  });
}

test.describe("desktop keeps inline actions", () => {
  test.use({ viewport: { width: 1280, height: 800 } });
  test("no overflow button at 1280px, export buttons inline", async ({ page }) => {
    await openLongChat(page, false);
    await expect(page.getByRole("button", { name: "المزيد من خيارات المحادثة" })).toBeHidden();
    await expect(page.getByRole("button", { name: "تصدير المحادثة (JSON)" })).toBeVisible();
  });
});

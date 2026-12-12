import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

function manyMessages(n: number, lastIsUser: boolean) {
  const out: Record<string, unknown>[] = [];
  for (let i = 1; i <= n; i++) {
    out.push({
      id: `m${i}`,
      sender_type: i === n ? (lastIsUser ? "user" : "agent") : i % 2 ? "user" : "agent",
      content: i === n ? "آخر رسالة في المحادثة" : `رسالة رقم ${i} ` + "نص طويل نوعا ما لملء السطر ".repeat(i % 3 + 1),
      created_at: `2026-12-04T09:${String(i % 60).padStart(2, "0")}:00Z`,
    });
  }
  return out;
}

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

for (const lastIsUser of [false, true]) test(`chat at 390px (last message from ${lastIsUser ? "user" : "agent"}): composer at the bottom, last message not covered`, async ({ page }, info) => {
  const state = newMockState({
    authenticated: true,
    conversations: [{ id: "c1", title: "محادثة طويلة", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0 }],
    messages: manyMessages(40, lastIsUser),
  });
  await page.addInitScript(() => document.cookie = "a30_session_hint=1; Path=/");
  await installMockApi(page, state);
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: info.outputPath("00-home.png") });
  await page.getByRole("button", { name: "القائمة", exact: true }).click(); // hamburger
  await page.getByRole("button", { name: "سجل المحادثات" }).first().click(); // expands the nested group
  await page.getByRole("button", { name: "عرض المزيد" }).click(); // unfolds the full list inline
  await page.getByText("محادثة طويلة").first().click();
  await expect(page.getByText("آخر رسالة في المحادثة")).toBeVisible();
  await page.waitForTimeout(600);
  await page.screenshot({ path: info.outputPath("02-chat.png") });
  const g = await page.evaluate(() => {
    const r = (el: { getBoundingClientRect?: () => DOMRect; toJSON?: () => unknown } | null) => (el ? (el.getBoundingClientRect ? el.getBoundingClientRect().toJSON() : el.toJSON!()) : null);
    const ta = document.querySelector("textarea.conv-input");
    const msgs = Array.from(document.querySelectorAll(".msg"));
    const last = msgs[msgs.length - 1];
    const parts = Array.from(last?.querySelectorAll(".msg-text, .msg-who") ?? []);
    const lastText = parts.length ? { toJSON: () => ({ left: Math.min(...parts.map((e) => e.getBoundingClientRect().left)), right: Math.max(...parts.map((e) => e.getBoundingClientRect().right)), top: Math.min(...parts.map((e) => e.getBoundingClientRect().top)), bottom: Math.max(...parts.map((e) => e.getBoundingClientRect().bottom)) }) } : last;
    const fab = document.querySelector(".w8-fab");
    const log = document.querySelector(".conv-messages");
    return { vh: window.innerHeight, ta: r(ta), last: r(last), lastText: r(lastText), fab: r(fab), log: r(log), scrollTop: (log as HTMLElement)?.scrollTop, scrollH: (log as HTMLElement)?.scrollHeight, clientH: (log as HTMLElement)?.clientHeight, docScroll: document.documentElement.scrollHeight };
  });
  console.log("GEOM", JSON.stringify(g));
  // Composer is in the bottom third of the viewport, below the messages.
  expect(g.ta!.top).toBeGreaterThan(g.vh * 0.6);
  expect(g.ta!.bottom).toBeLessThanOrEqual(g.vh + 1);
  expect(g.last!.bottom).toBeLessThanOrEqual(g.ta!.top + 1);
  // Floating "remember" bubble must not cover the last message text (it can touch the time button hit area and bubble corner, reported separately).
  const lt = g.lastText as { left: number; right: number; top: number; bottom: number };
  const overlap = !(g.fab!.right < lt.left || g.fab!.left > lt.right || g.fab!.bottom < lt.top || g.fab!.top > lt.bottom);
  expect(overlap, "fab covers the last message text or time").toBe(false);
});

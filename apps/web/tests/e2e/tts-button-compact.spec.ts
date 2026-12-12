import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

test.use({ viewport: { width: 393, height: 751 }, hasTouch: true, isMobile: true });

for (const lang of ["en", "ar"] as const) {
  test(`assistant reply play control is a compact labeled button (${lang})`, async ({ page }) => {
    const state = newMockState({
      authenticated: true,
      conversations: [{ id: "c1", title: "Chat one", project_id: "p1", created_at: "2026-12-04T09:00:00Z", updated_at: "2026-12-04T10:00:00Z", unread_count: 0, last_message: "hi" }],
      messages: [
        { id: "m1", sender_type: "user", content: "hello", created_at: "2026-12-04T09:00:00Z" },
        { id: "m2", sender_type: "agent", content: "hi, how can I help with your project today?", created_at: "2026-12-04T09:01:00Z" },
      ],
    });
    await page.addInitScript((l) => { document.cookie = "a30_session_hint=1; Path=/"; localStorage.setItem("ai_pref_lang", l); }, lang);
    await installMockApi(page, state);
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => (document.querySelectorAll(".bottom-tabs .tab")[2] as HTMLElement).click());
    await page.locator(".conv-back").dispatchEvent("click");
    await page.locator(".conv-row-btn").first().dispatchEvent("click");
    const btn = page.locator(".voice-play-btn").first();
    await expect(btn).toBeVisible();
    const b = await btn.boundingBox();
    expect(b!.height).toBeGreaterThanOrEqual(44);
    expect(b!.width).toBeGreaterThanOrEqual(44);
    expect(b!.width).toBeLessThan(170); // was a full-width bar (~290px)
    await expect(btn.locator(".voice-play-label")).toHaveText(lang === "ar" ? "استماع" : "Listen");
    await page.screenshot({ path: `test-results/tts-compact-${lang}.png` });
  });
}

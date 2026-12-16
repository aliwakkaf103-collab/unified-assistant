import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

// body.auth-screen replaces body:has(.login-card) (Chrome 83 has no :has): the install banner is hidden on login.
test("login screen sets body.auth-screen, hides the install banner and clears the flag after sign-in", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("ai_pref_lang", "en"));
  await installMockApi(page, newMockState());
  await page.goto("/");
  await expect(page.locator(".login-card")).toBeVisible();
  await expect(page.locator("body.auth-screen")).toHaveCount(1);
  // A banner placed on the page while the login card is up must be display:none.
  const display = await page.evaluate(() => {
    const d = document.createElement("div");
    d.className = "pwa-install-banner";
    document.body.appendChild(d);
    const v = getComputedStyle(d).display;
    d.remove();
    return v;
  });
  expect(display).toBe("none");
  await page.screenshot({ path: "test-results/auth-screen-banner.png" });
  await page.getByLabel(/email/i).first().fill("qa@example.test");
  await page.locator('input[type="password"]').first().fill("not-a-real-password");
  await page.locator('form button[type="submit"], form .btn-primary').first().click();
  await expect(page.locator("body.auth-screen")).toHaveCount(0);
});

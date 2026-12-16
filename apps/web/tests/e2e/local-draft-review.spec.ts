import { expect, test } from "@playwright/test";
import { installMockApi, newMockState } from "./helpers/mockApi";

const review = "5043ab00-771f-4a90-b543-0ebab5490ac1";
const exact = "حفظت مسودة وحدة بصندوق الاختبار المحلي. ما وصل شي لـ Gmail وما انبعت شي.";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

test("review card has a local-only save action and shows the verified unsent receipt", async ({ page }) => {
  const at = "2026-12-04T10:00:00Z";
  const mock = newMockState({ authenticated: true });
  const issued = { id: "m1", sender_type: "agent", created_at: at,
      content: "تجربة محلية، ما رح تغيّر شي بحساب Gmail.\nما حفظت شي لسا. رح تنحفظ كمسودة بلا إرسال من المتصفح السحابي.\nالحساب: test@example.invalid\nإلى: to@example.invalid\nالموضوع: موعد تجريبي\n\nمرحبا، شو رأيك بكرا؟",
      attachments: [{ type: "local_gmail_draft_preview" }, { type: "local_gmail_draft_approval", id: review, status: "pending" }] };
  let writes = 0;
  await page.route("**/*", (route) => new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort());
  await installMockApi(page, mock);
  await page.route("**/conversations/c1/messages", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    mock.messages.push(issued);
    return route.fulfill({ status: 202, json: { data: { message_id: "request-fixture" } } });
  });
  await page.route(`**/conversations/c1/local-draft-review/${review}`, (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({ confirm: "save_local_unsent_draft" });
    writes++;
    return route.fulfill({ json: { data: { status: "saved", reply: exact } } });
  });
  await page.addInitScript(() => { document.cookie = "a30_session_hint=1; Path=/"; });
  await page.goto("/");
  const composer = page.locator("textarea.conv-input");
  await composer.fill("بدي تجهّزلي مسودة عالجيميل");
  await page.getByRole("button", { name: "إرسال", exact: true }).click();
  const button = page.getByRole("button", { name: "احفظ مسودة اختبار، بلا إرسال" });
  await expect(button).toBeVisible();
  expect(writes).toBe(0);
  if (process.env.A30_REVIEW_SCREENSHOT_DIR) await page.screenshot({ path: `${process.env.A30_REVIEW_SCREENSHOT_DIR}/a30-wave72-before.png` });
  await button.click();
  await expect(page.getByText(exact)).toBeVisible();
  await expect(button).toHaveCount(0);
  expect(writes).toBe(1);
  if (process.env.A30_REVIEW_SCREENSHOT_DIR) await page.screenshot({ path: `${process.env.A30_REVIEW_SCREENSHOT_DIR}/a30-wave72-after.png` });
});

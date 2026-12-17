import { expect, test, type Page } from "@playwright/test";
import { installMockApi, newMockState, type MockState } from "./helpers/mockApi";

async function openAuthed(page: Page, state: MockState) {
  state.authenticated = true;
  await page.addInitScript(() => document.cookie = "a30_session_hint=1; Path=/");
  await installMockApi(page, state);
  await page.goto("/");
}

test.describe("account menu", () => {
  test("stays open when projects finish loading after it was opened (no focus steal)", async ({ page }) => {
    const state = newMockState({ delays: { "/projects": 1500 } });
    await openAuthed(page, state);
    await page.getByTestId("user-menu").click();
    await expect(page.locator(".user-menu-panel")).toBeVisible();
    // Wait for the delayed /projects response and the re-render it triggers.
    await page.waitForResponse((r) => r.url().includes("/projects"));
    await page.waitForTimeout(500);
    await expect(page.locator(".user-menu-panel")).toBeVisible();
  });
});

test.describe("signed-in Arabic flow (mocked API)", () => {
  test("login with email and password reaches the app", async ({ page }) => {
    const state = newMockState();
    await installMockApi(page, state);
    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await page.locator("#auth-email").fill("qa@example.test");
    await page.locator("#auth-password").fill("fake-password-1");
    await page.getByRole("button", { name: "دخول", exact: true }).click();
    await expect(page.getByRole("button", { name: "المحادثات" }).first()).toBeVisible();
    const login = state.calls.find((c) => c.path === "/auth/session" && c.method === "POST");
    expect(login).toBeTruthy();
    await expect(page.locator("#auth-email")).toHaveCount(0);
  });

  test("first message creates a conversation and shows the reply", async ({ page }) => {
    const state = newMockState();
    await openAuthed(page, state);
    // First load already opens the new chat. Clicking its active navigation
    // button takes focus from the composer without opening a different screen.
    await expect(page.getByRole("combobox", { name: "المشروع النشط" })).toHaveValue("p1");
    const box = page.getByLabel("اكتب رسالتك هنا...");
    await expect(box).toBeFocused(); // fine pointer: composer autofocus still works
    await box.fill("مرحبا");
    await page.getByRole("button", { name: "إرسال", exact: true }).click();
    await expect(page.getByText("تمام، وصلتني رسالتك.")).toBeVisible();
    await expect(box).toHaveValue("");
    expect(state.calls.filter((c) => c.method === "POST" && c.path === "/conversations")).toHaveLength(1);
  });

  test("failed send: composer clears into the failed bubble, Dismiss restores the text", async ({ page }) => {
    const state = newMockState({ failMessagePosts: true });
    await openAuthed(page, state);
    await page.getByRole("button", { name: "المحادثات" }).first().click();
    const box = page.getByLabel("اكتب رسالتك هنا...");
    await box.fill("رسالة ستفشل");
    await page.getByRole("button", { name: "إرسال", exact: true }).click();
    const bubble = page.locator(".msg-failed");
    await expect(bubble).toBeVisible();
    await expect(bubble).toContainText("فشل الإرسال");
    await expect(bubble).toContainText("رسالة ستفشل");
    await expect(box).toHaveValue("");
    const posts = () => state.calls.filter((c) => c.method === "POST" && /\/messages$/.test(c.path)).length;
    expect(posts()).toBe(1);
    await bubble.getByRole("button", { name: "تجاهل" }).click();
    await expect(bubble).toHaveCount(0);
    await expect(box).toHaveValue("رسالة ستفشل");
    expect(posts()).toBe(1);
  });

  test("failed send then Retry succeeds without duplicating", async ({ page }) => {
    const state = newMockState({ failMessagePosts: true });
    await openAuthed(page, state);
    await page.getByRole("button", { name: "المحادثات" }).first().click();
    await page.getByLabel("اكتب رسالتك هنا...").fill("حاول مرة ثانية");
    await page.getByRole("button", { name: "إرسال", exact: true }).click();
    const bubble = page.locator(".msg-failed");
    await expect(bubble).toBeVisible();
    state.failMessagePosts = false;
    await bubble.getByRole("button", { name: "إعادة المحاولة" }).click();
    await expect(bubble).toHaveCount(0);
    await expect(page.getByText("تمام، وصلتني رسالتك.")).toBeVisible();
    const userMsgs = state.messages.filter((m) => m.sender_type === "user");
    expect(userMsgs).toHaveLength(1);
  });

  test("approvals checkboxes have a 44px hit area", async ({ page }) => {
    const state = newMockState({
      approvals: [
        { id: "a1", action_type: "send_email", risk_level: "high", status: "pending" },
        { id: "a2", action_type: "delete_file", risk_level: "medium", status: "pending" },
      ],
    });
    await openAuthed(page, state);
    await page.getByRole("button", { name: "الأدوات والموافقات" }).first().click();
    const labels = page.locator("label.hit44");
    await expect(labels).toHaveCount(3); // select-all + one per pending row
    for (let i = 0; i < 3; i++) {
      const b = await labels.nth(i).boundingBox();
      expect(b, `label ${i} box`).not.toBeNull();
      expect(b!.width).toBeGreaterThanOrEqual(44);
      expect(b!.height).toBeGreaterThanOrEqual(44);
    }
    // Clicking the label area outside the 13px box toggles the checkbox.
    const row = page.getByRole("checkbox", { name: /send_email/ });
    const lb = (await labels.nth(1).boundingBox())!;
    await page.mouse.click(lb.x + 3, lb.y + 3);
    await expect(row).toBeChecked();
  });

  test("language switch flips to English LTR and back, and persists across reload", async ({ page }) => {
    const state = newMockState();
    await openAuthed(page, state);
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await page.getByRole("button", { name: "اللغة والمظهر" }).first().click();
    await page.getByRole("combobox", { name: "اللغة والاتجاه" }).selectOption({ label: "English (LTR)" });
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    // Back to Arabic through the account menu.
    await expect(page.getByRole("button", { name: "Conversations" }).first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.getByTestId("user-menu").click();
    await expect(page.locator(".user-menu-panel")).toBeVisible();
    await page.locator(".user-menu-item", { hasText: "عربي" }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "ar");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  });
});

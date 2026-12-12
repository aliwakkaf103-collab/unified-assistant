// Manual browser verification: logs in with the dev-seed owner, sends a
// smalltalk question, screenshots login/app/chat/mobile. Needs the API on
// :8000 and vite dev on :5173; run: node scripts/ui-check.mjs
import { chromium } from 'playwright';

const base = 'http://127.0.0.1:5173/';
const shot = (p, name) => p.screenshot({ path: `/tmp/${name}.png`, fullPage: false });

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
page.setDefaultTimeout(15000);

await page.goto(base, { waitUntil: 'domcontentloaded' });
await page.waitForSelector('#auth-email', { timeout: 20000 });
await shot(page, 'ui-01-login');

await page.fill('#auth-email', 'owner@ai-platform.local');
await page.fill('#auth-password', 'Admin123!');
await page.click('button[type="submit"]');

// Land in the app; make sure a conversation with a composer is open.
await page.waitForSelector('textarea.conv-input, .conv-item, [data-testid="new-conversation"], nav', { timeout: 25000 });
await page.waitForTimeout(2500);
if (!(await page.$('textarea.conv-input'))) {
  const item = await page.$('.conv-item');
  if (item) { await item.click(); await page.waitForTimeout(1500); }
}
if (!(await page.$('textarea.conv-input'))) {
  const btns = await page.$$('button');
  for (const b of btns) {
    const label = ((await b.getAttribute('aria-label')) || (await b.innerText().catch(() => '')) || '').trim();
    if (/new|جديد|محادثة/i.test(label)) { await b.click(); break; }
  }
  await page.waitForTimeout(2000);
}
await shot(page, 'ui-02-app-landing');

const composer = await page.$('textarea.conv-input');
if (composer) {
  await composer.click();
  await composer.fill('شو بتقدر تعمل؟');
  await page.keyboard.press('Enter');
  // Deterministic smalltalk capability answer needs no model; give the turn time.
  await page.waitForTimeout(9000);
  await shot(page, 'ui-03-chat-reply');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(1200);
  await shot(page, 'ui-04-chat-mobile');
  console.log('COMPOSER_OK');
} else {
  console.log('NO_COMPOSER');
}
await browser.close();
console.log('DONE');

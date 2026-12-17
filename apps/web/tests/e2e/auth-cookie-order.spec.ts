import { createServer } from "node:http";
import { expect, test } from "@playwright/test";
import { createServer as createVite } from "vite";

// A synthetic HTTP server uses ordinary Set-Cookie headers. It deliberately
// rejects overlapping session writes instead of modeling a stale cookie change.
for (const nextOperation of ["sign-in", "refresh"] as const) {
  test(`same-origin tabs order a pending refresh before a second tab's ${nextOperation}`, async ({ context }) => {
    const vite = await createVite({ configFile: false, appType: "custom", optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, hmr: false, ws: false } });
    let refreshArrived!: () => void, finishRefresh!: () => void;
    const refreshStarted = new Promise<void>((done) => { refreshArrived = done; });
    const allowRefresh = new Promise<void>((done) => { finishRefresh = done; });
    const writes: string[] = [];
    let active = false;
    let overlap = false;
    const server = createServer(async (req, res) => {
      const path = new URL(req.url || "/", "http://localhost").pathname;
      const json = (body: unknown, status = 200, cookie?: string[]) => {
        res.writeHead(status, { "Content-Type": "application/json", ...(cookie ? { "Set-Cookie": cookie } : {}) }).end(JSON.stringify(body));
      };
      if (path === "/" || path === "/second") {
        res.writeHead(200, { "Content-Type": "text/html", ...(path === "/" ? { "Set-Cookie": ["fixture_session=initial; Path=/; HttpOnly; SameSite=Strict", "ai_csrf_token=synthetic-initial; Path=/; SameSite=Strict", "a30_browser_session_generation=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; Path=/; SameSite=Strict"] } : {}) });
        res.end('<!doctype html><title>Synthetic login test</title><script type="module">import { apiFetch } from "/src/api/client.ts"; window.fixtureApi = apiFetch;</script>');
      } else if (path === "/api/v1/auth/refresh") {
        if (active) { overlap = true; json({ error: { code: "CONFLICT" } }, 409); return; }
        active = true;
        writes.push("refresh-start");
        refreshArrived();
        await allowRefresh;
        active = false;
        writes.push("refresh-finish");
        json({ data: {} }, 200, ["fixture_session=current; Path=/; HttpOnly; SameSite=Strict", "ai_csrf_token=synthetic-rotated; Path=/; SameSite=Strict"]);
      } else if (path === "/api/v1/auth/session") {
        if (active) { overlap = true; json({ error: { code: "CONFLICT" } }, 409); return; }
        writes.push("login");
        json({ data: { ok: true } }, 200, ["fixture_session=signed-in; Path=/; HttpOnly; SameSite=Strict", "ai_csrf_token=synthetic-new; Path=/; SameSite=Strict", "a30_browser_session_generation=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb; Path=/; SameSite=Strict"]);
      } else if (path === "/api/v1/tasks") {
        if (String(req.headers.cookie).includes("fixture_session=initial")) json({}, 401);
        else json({ data: { items: [] } });
      } else if (path === "/api/v1/me") {
        json({ data: { ownerLabel: String(req.headers.cookie).includes("fixture_session=signed-in") ? "new-verified" : "other-fixture" } });
      } else vite.middlewares(req, res);
    });
    await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
    const address = server.address();
    if (!address || typeof address === "string") throw new Error("test listener missing");
    const url = `http://127.0.0.1:${address.port}`;
    try {
      const first = await context.newPage(), second = await context.newPage();
      await first.goto(url);
      await second.goto(`${url}/second`);
      const apiExists = () => typeof (window as any).fixtureApi === "function";
      await first.waitForFunction(apiExists);
      await second.waitForFunction(apiExists);
      expect(await first.evaluate(() => Boolean(navigator.locks))).toBe(true);
      const prior = first.evaluate(() => (window as any).fixtureApi("/tasks").catch(() => null));
      await refreshStarted;
      const next = second.evaluate((operation) => operation === "sign-in"
        ? (window as any).fixtureApi("/auth/session", { method: "POST", body: "{}" }).catch(() => null)
        : (window as any).fixtureApi("/tasks").catch(() => null), nextOperation);
      // The inflight operation must hold a browser-origin lock until the cookie
      // response. Wait until the second request is queued, or the fixture rejects an overlap.
      await expect.poll(async () => overlap || await second.evaluate(async () => (await navigator.locks.query()).pending.length > 0),
        { intervals: [20, 50, 100], timeout: 3000 }).toBe(true);
      finishRefresh();
      await prior;
      expect(overlap).toBe(false);
      if (nextOperation === "sign-in") {
        expect(await next).toEqual({ ok: true });
        expect(writes).toEqual(["refresh-start", "refresh-finish", "login"]);
        expect(await second.evaluate(() => (window as any).fixtureApi("/me"))).toEqual({ ownerLabel: "new-verified" });
      } else {
        expect(await next).toEqual({ items: [] });
        expect(writes).toEqual(["refresh-start", "refresh-finish"]);
      }
    } finally {
      finishRefresh();
      server.closeAllConnections();
      await new Promise<void>((done) => server.close(() => done()));
      await vite.close();
    }
  });
}

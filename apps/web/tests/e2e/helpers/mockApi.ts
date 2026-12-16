import type { Page, Route } from "@playwright/test";

/**
 * Minimal in-browser mock of the A30 API (/api/v1/*), enough for the signed-in Arabic flow.
 * No real backend, no secrets: credentials used by specs are fake literals.
 */
export interface MockState {
  authenticated: boolean;
  failMessagePosts: boolean;
  conversations: Record<string, unknown>[];
  messages: Record<string, unknown>[];
  approvals: Record<string, unknown>[];
  /** Artificial latency per API path (ms), to open UI before data arrives. */
  delays: Record<string, number>;
  calls: { method: string; path: string; body: unknown }[];
}

export function newMockState(over: Partial<MockState> = {}): MockState {
  return {
    authenticated: false,
    failMessagePosts: false,
    conversations: [],
    messages: [],
    approvals: [],
    delays: {},
    calls: [],
    ...over,
  };
}

const NOW = "2026-12-04T10:00:00Z";

function ok(route: Route, data: unknown, status = 200) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify({ data, meta: { request_id: "e2e", schema_version: "1.0" } }) });
}
function err(route: Route, status: number, code: string, message: string) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify({ error: { code, message, details: {} }, meta: { request_id: "e2e", schema_version: "1.0" } }) });
}

export async function installMockApi(page: Page, state: MockState): Promise<void> {
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname.replace(/^.*\/api\/v1/, "");
    const method = req.method();
    let body: unknown = null;
    try { body = req.postDataJSON(); } catch { body = null; }
    state.calls.push({ method, path, body });
    if (state.delays[path]) await new Promise((r) => setTimeout(r, state.delays[path]));

    if (path === "/auth/session-state") return ok(route, { authenticated: state.authenticated });
    if (path === "/auth/session" && method === "POST") {
      state.authenticated = true;
      return ok(route, { access_token: "e2e-access", refresh_token: "e2e-refresh", csrf_token: "e2e-csrf" });
    }
    if (path === "/auth/logout") { state.authenticated = false; return ok(route, {}); }
    if (path.startsWith("/auth/")) return ok(route, {});
    if (!state.authenticated) return err(route, 401, "UNAUTHENTICATED", "Missing authentication token");

    if (path === "/me") {
      return ok(route, {
        user: { id: "u1", email: "qa@example.test", display_name: "QA", role: "owner" },
        tenant: { id: "t1", name: "QA", slug: "qa" },
        permissions: ["*"],
      });
    }
    if (path === "/projects") return ok(route, { items: [{ id: "p1", name: "Main", status: "active" }] });
    if (path === "/conversations" && method === "GET") return ok(route, { items: state.conversations });
    if (path === "/conversations" && method === "POST") {
      const conv = { id: "c1", title: "", project_id: "p1", created_at: NOW, updated_at: NOW, unread_count: 0 };
      state.conversations = [conv];
      return ok(route, conv, 201);
    }
    const msgs = path.match(/^\/conversations\/([^/]+)\/messages/);
    if (msgs && method === "GET") return ok(route, { items: state.messages, prev_cursor: null });
    if (msgs && method === "POST") {
      if (state.failMessagePosts) return err(route, 503, "SERVICE_UNAVAILABLE", "Service unavailable");
      const content = String((body as { content?: string } | null)?.content ?? "");
      state.messages.push(
        { id: `m${state.messages.length + 1}`, sender_type: "user", content, created_at: NOW },
        { id: `m${state.messages.length + 2}`, sender_type: "agent", content: "تمام، وصلتني رسالتك.", created_at: NOW },
      );
      return ok(route, { id: "m-new" }, 201);
    }
    if (/^\/conversations\/[^/]+\/read/.test(path)) return ok(route, {});
    if (path === "/approvals") return ok(route, { items: state.approvals });
    const dec = path.match(/^\/approvals\/([^/]+)\/decision/);
    if (dec) return ok(route, { id: dec[1], status: "approved" });
    if (path === "/budgets") return ok(route, { daily_limit_usd: 1, monthly_limit_usd: 5 });
    return ok(route, { items: [] });
  });
}

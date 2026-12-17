// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "./client";
import { advanceAuthEpoch } from "./authEpoch";
import { SESSION_EXPIRED_EVENT } from "./sessionExpiry";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("session expiry event", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("fires when a data request 401s and the refresh fails", async () => {
    const fetchMock = vi.fn(async (url: string) => (String(url).includes("/auth/refresh") ? json(401, { error: { code: "UNAUTHENTICATED", message: "Refresh token expired" } }) : json(401, { error: { code: "UNAUTHENTICATED", message: "Invalid or expired token" } })));
    vi.stubGlobal("fetch", fetchMock);
    const on = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, on);
    await expect(apiFetch("/tasks")).rejects.toMatchObject({ status: 401 });
    window.removeEventListener(SESSION_EXPIRED_EVENT, on);
    expect(on).toHaveBeenCalledTimes(1);
  });

  it("does not fire for a failed login (auth path)", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(401, { error: { code: "UNAUTHENTICATED", message: "Invalid credentials" } })));
    const on = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, on);
    await expect(apiFetch("/auth/session", { method: "POST" })).rejects.toMatchObject({ status: 401 });
    window.removeEventListener(SESSION_EXPIRED_EVENT, on);
    expect(on).not.toHaveBeenCalled();
  });

  it("does not fire when the refresh succeeds and the retry works", async () => {
    let n = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (String(url).includes("/auth/refresh")) return json(200, { data: {} });
      n += 1;
      return n === 1 ? json(401, { error: { code: "UNAUTHENTICATED", message: "Invalid or expired token" } }) : json(200, { data: { ok: true } });
    }));
    const on = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, on);
    await expect(apiFetch("/tasks")).resolves.toEqual({ ok: true });
    window.removeEventListener(SESSION_EXPIRED_EVENT, on);
    expect(on).not.toHaveBeenCalled();
  });
  it("drops a stale 401 without refreshing or expiring the newer session", async () => {
    let resolve!: (response: Response) => void;
    const fetchMock = vi.fn(() => new Promise<Response>((done) => { resolve = done; }));
    vi.stubGlobal("fetch", fetchMock);
    const old = apiFetch("/tasks");
    const on = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, on);
    try {
      advanceAuthEpoch(true);
      resolve(json(401, { error: { code: "UNAUTHENTICATED" } }));
      await expect(old).rejects.toMatchObject({ code: "SESSION_CHANGED" });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(on).not.toHaveBeenCalled();
    } finally { window.removeEventListener(SESSION_EXPIRED_EVENT, on); }
  });

  it("never reuses a pending refresh from the previous auth generation", async () => {
    let oldResponse!: (response: Response) => void;
    let oldStarted!: () => void;
    const oldRefresh = new Promise<void>((done) => { oldStarted = done; });
    let refreshes = 0, requests = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/refresh")) {
        refreshes++;
        if (refreshes === 1) return new Promise<Response>((done) => { oldResponse = done; oldStarted(); });
        return json(200, { data: {} });
      }
      return ++requests < 3 ? json(401, {}) : json(200, { data: { owner: "current" } });
    }));
    const old = apiFetch("/tasks");
    await oldRefresh;
    advanceAuthEpoch(true);
    await expect(apiFetch("/tasks")).resolves.toEqual({ owner: "current" });
    oldResponse(json(200, { data: {} }));
    await expect(old).rejects.toMatchObject({ code: "SESSION_CHANGED" });
    expect(refreshes).toBe(2);
    expect(requests).toBe(3);
  });

});

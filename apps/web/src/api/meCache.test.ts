// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ME_CACHE_TTL_MS, apiFetch, apiFetchMe, clearMeCache, primeMeCache } from "./client";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("B033: GET /me cache", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    clearMeCache();
    fetchMock = vi.fn(async () => jsonResponse({ data: { user: { id: "u1" } } }));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("answers the second call from the cache within 30 s", async () => {
    const t0 = 1_000_000;
    await apiFetchMe({ now: t0 });
    const again = await apiFetchMe<{ user: { id: string } }>({ now: t0 + ME_CACHE_TTL_MS - 1 });
    expect(again.user.id).toBe("u1");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("refetches after the TTL and when forced", async () => {
    const t0 = 2_000_000;
    primeMeCache({ user: { id: "old" } }, t0);
    await apiFetchMe({ now: t0 + ME_CACHE_TTL_MS + 1 });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await apiFetchMe({ force: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("any write clears the cache", async () => {
    primeMeCache({ user: { id: "old" } });
    await apiFetch("/projects", { method: "POST", body: "{}" });
    fetchMock.mockClear();
    await apiFetchMe();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("does not cache an error", async () => {
    fetchMock.mockImplementationOnce(async () => jsonResponse({ error: { code: "INTERNAL_ERROR", message: "x" } }, 500));
    await expect(apiFetchMe()).rejects.toBeTruthy();
    await apiFetchMe();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not repopulate /me with a response from the session that logged out", async () => {
    let finishOld!: (response: Response) => void;
    fetchMock.mockImplementationOnce(() => new Promise((resolve) => { finishOld = resolve; }));
    const old = apiFetchMe({ force: true }).catch(() => null);
    await apiFetch("/auth/logout", { method: "POST" });
    fetchMock.mockImplementationOnce(async () => jsonResponse({ data: { user: { id: "u2" } } }));
    await expect(apiFetchMe()).resolves.toMatchObject({ user: { id: "u2" } });
    finishOld(jsonResponse({ data: { user: { id: "u1" } } }));
    await old;
    await expect(apiFetchMe()).resolves.toMatchObject({ user: { id: "u2" } });
  });

});

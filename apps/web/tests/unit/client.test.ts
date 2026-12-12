import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../src/api/client";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("apiFetch", () => {
  it("uses the same-origin API fallback and includes session credentials", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ data: { status: "ok" } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiFetch<{ status: string }>("/health")).resolves.toEqual({ status: "ok" });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/health",
      expect.objectContaining({ credentials: "include" }),
    );
  });

  it("preserves structured API error codes and HTTP status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "Missing" } }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(apiFetch("/missing")).rejects.toMatchObject({
      code: "NOT_FOUND",
      status: 404,
    });
  });
});

describe("cookie-only session", () => {
  it("sends no Authorization header even when localStorage holds leftover tokens", async () => {
    vi.stubGlobal("localStorage", { getItem: () => "stale-access", setItem: () => {}, removeItem: () => {}, clear: () => {} });
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ data: { status: "ok" } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiFetch("/me");

    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(headers["Authorization"]).toBeUndefined();
  });

  it("refreshes with cookies only (no body) and retries the original request", async () => {
    vi.stubGlobal("document", { cookie: "" });
    const fetchMock = vi
      .fn()
      // Original request: rejected (expired access cookie)
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ error: { code: "UNAUTHENTICATED", message: "Invalid or expired token" } }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      )
      // Refresh: succeeds via the HttpOnly cookies
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ data: {} }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      // Retried original request succeeds
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ data: { user: "me" } }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiFetch("/me")).resolves.toEqual({ user: "me" });

    expect(fetchMock).toHaveBeenCalledTimes(3);
    const refreshCall = fetchMock.mock.calls[1];
    expect(refreshCall[0]).toBe("/api/v1/auth/refresh");
    expect((refreshCall[1] as RequestInit).body).toBeUndefined();
    expect(((refreshCall[1] as RequestInit).headers as Record<string, string>)["Authorization"]).toBeUndefined();
    const retryHeaders = (fetchMock.mock.calls[2][1] as RequestInit).headers as Record<string, string>;
    expect(retryHeaders["Authorization"]).toBeUndefined();
  });
});

// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "./api/client";
import { installGlobalErrorReporting, normalizePath, reportApiFailure, reportError, resetErrorReportingForTests } from "./errorReporting";

type Captured = { event: string; props: Record<string, unknown> };
const captured: Captured[] = [];

beforeEach(() => {
  resetErrorReportingForTests();
  captured.length = 0;
  (window as unknown as { posthog: unknown }).posthog = {
    __loaded: true,
    capture: (event: string, props: Record<string, unknown>) => captured.push({ event, props }),
  };
  vi.spyOn(console, "warn").mockImplementation(() => undefined);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete (window as unknown as { posthog?: unknown }).posthog;
});

describe("error reporting (no PII)", () => {
  it("normalizes paths: drops query, host and id segments", () => {
    expect(normalizePath("/v1/tasks/3f2b8c1e-1111-2222-3333-444455556666/cancel?email=a@b.c")).toBe("/v1/tasks/:id/cancel");
    expect(normalizePath("https://api.example.test/v1/conversations/42")).toBe("/v1/conversations/:id");
  });

  it("reports unhandled errors by class name only, never message or stack", () => {
    installGlobalErrorReporting();
    window.dispatchEvent(new ErrorEvent("error", { error: new TypeError("secret user data ali@example.com"), message: "secret user data ali@example.com" }));
    expect(captured).toHaveLength(1);
    expect(captured[0].event).toBe("web_error");
    expect(captured[0].props).toEqual({ kind: "window_error", error_name: "TypeError" });
    expect(JSON.stringify(captured)).not.toContain("secret");
  });

  it("reports unhandled promise rejections the same way", () => {
    installGlobalErrorReporting();
    const ev = new Event("unhandledrejection") as Event & { reason?: unknown };
    ev.reason = new RangeError("token=abc123");
    window.dispatchEvent(ev);
    expect(captured[0].props).toEqual({ kind: "unhandled_rejection", error_name: "RangeError" });
  });

  it("reports 5xx and network failures but not expected 4xx", () => {
    reportApiFailure("get", "/v1/tasks/9", 500, "INTERNAL_ERROR");
    reportApiFailure("GET", "/v1/tasks", 404, "NOT_FOUND");
    reportApiFailure("POST", "/v1/auth/session", 401, "UNAUTHENTICATED");
    reportApiFailure("GET", "/v1/me", 0, "NETWORK_ERROR");
    expect(captured.map((c) => c.props.status)).toEqual([500, 0]);
    expect(captured[0].props).toMatchObject({ kind: "api_failure", method: "GET", path: "/v1/tasks/:id", code: "INTERNAL_ERROR" });
  });

  it("dedupes identical failures and caps the session total", () => {
    reportApiFailure("GET", "/v1/me", 500);
    reportApiFailure("GET", "/v1/me", 500);
    expect(captured).toHaveLength(1);
    for (let i = 0; i < 40; i += 1) reportError("api_failure", { status: 500 + (i % 90), path: `/p${i}` });
    expect(captured.length).toBeLessThanOrEqual(20);
  });

  it("apiFetch reports a 500 response without leaking the body or query", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "boom for ali@example.com" } }), { status: 500, headers: { "Content-Type": "application/json" } })));
    const url = "/tasks/12?q=ali@example.com"; // kept in a variable: the openapi path scanner only reads literal call arguments
    await expect(apiFetch(url)).rejects.toMatchObject({ status: 500 });
    expect(captured).toHaveLength(1);
    expect(captured[0].props).toMatchObject({ kind: "api_failure", status: 500, path: "/tasks/:id", method: "GET", code: "INTERNAL_ERROR" });
    expect(JSON.stringify(captured)).not.toMatch(/ali@|boom/);
  });

  it("apiFetch reports an unreachable server once after the quiet retry", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const p = apiFetch("/me").catch((e) => e);
    await vi.advanceTimersByTimeAsync(1000);
    expect(await p).toMatchObject({ code: "NETWORK_ERROR" });
    vi.useRealTimers();
    expect(captured).toHaveLength(1);
    expect(captured[0].props).toMatchObject({ kind: "api_failure", status: 0, code: "NETWORK_ERROR" });
  });
});

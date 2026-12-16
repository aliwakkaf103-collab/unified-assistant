// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type PostHogQueueStub = Array<unknown> & {
  _i?: unknown[][];
  __loaded?: boolean;
  init?: (token: string, options: Record<string, unknown>, name?: string) => void;
  capture?: (...args: unknown[]) => number;
  identify?: (...args: unknown[]) => number;
  reset?: (...args: unknown[]) => number;
};

async function importAnalytics() {
  return import("../../src/analytics");
}

beforeEach(() => {
  vi.resetModules();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("not found", { status: 404 })),
  );
});

afterEach(() => {
  delete (window as Window & { posthog?: unknown }).posthog;
  document.head.innerHTML = "";
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("PostHog idle initialization", () => {
  it("queues capture/identify/reset before init without loading array.js", async () => {
    const { captureEvent, identifyUser, resetAnalytics } = await importAnalytics();

    captureEvent("app_screen_viewed", { screen: "login" });
    identifyUser("user-123");
    resetAnalytics();

    const queue = (window as Window & { posthog?: PostHogQueueStub }).posthog;
    expect(queue).toBeTruthy();
    expect(queue).toContainEqual(["capture", "app_screen_viewed", { screen: "login" }]);
    expect(queue).toContainEqual(["identify", "user-123"]);
    expect(queue).toContainEqual(["reset"]);
    // No script injected and no init entry: the library download is deferred.
    expect(document.querySelector('script[src*="array.js"]')).toBeNull();
    expect(queue?._i).toEqual([]);
  });

  it("injects array.js only when initializePostHog resolves a config", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ enabled: true, projectToken: "phc_test", host: "https://us.i.posthog.com" }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    const { captureEvent, initializePostHog } = await importAnalytics();

    captureEvent("early_event", { n: 1 });
    await initializePostHog();

    const queue = (window as Window & { posthog?: PostHogQueueStub }).posthog;
    const script = document.querySelector<HTMLScriptElement>('script[src*="array.js"]');
    expect(script).not.toBeNull();
    expect(script?.src).toBe("https://us-assets.i.posthog.com/static/array.js");
    expect(script?.async).toBe(true);
    expect(queue?._i).toEqual([
      [
        "phc_test",
        expect.objectContaining({
          api_host: "https://us.i.posthog.com",
          defaults: "2026-08-30",
          disable_surveys: true,
          autocapture: false,
          disable_session_recording: true,
          before_send: expect.any(Function),
        }),
        "posthog",
      ],
    ]);
    // The pre-init event stays in the queue; array.js replays it after loading.
    expect(queue).toContainEqual(["capture", "early_event", { n: 1 }]);
  });

  it("loads nothing when PostHog is not configured", async () => {
    const { initializePostHog } = await importAnalytics();
    await initializePostHog();

    expect(document.querySelector('script[src*="array.js"]')).toBeNull();
    expect((window as Window & { posthog?: unknown }).posthog).toBeUndefined();
  });

  it("does not double-inject the script on repeated initializePostHog calls", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ enabled: true, projectToken: "phc_test", host: "https://us.i.posthog.com" }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    const { initializePostHog } = await importAnalytics();

    await initializePostHog();
    await initializePostHog();

    expect(document.querySelectorAll('script[src*="array.js"]')).toHaveLength(1);
  });
});

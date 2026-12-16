import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { describe, expect, it } from "vitest";
import { isNetworkNoise, scrubEvent } from "../../src/analytics";

const exc = (value: string, extra: Record<string, unknown> = {}) => ({ event: "$exception", properties: { $exception_list: [{ type: "TypeError", value }], ...extra } });

describe("exception autocapture drops network noise only", () => {
  it.each(["Failed to fetch", "Load failed", "NetworkError when attempting to fetch resource.", "The network connection was lost.", "Network request failed", "failed to fetch"])(
    "drops %s",
    (m) => {
      expect(isNetworkNoise(exc(m))).toBe(true);
      expect(scrubEvent(exc(m))).toBeNull();
    },
  );
  it("keeps real exceptions and other events", () => {
    expect(scrubEvent(exc("Cannot read properties of undefined"))).not.toBeNull();
    expect(scrubEvent(exc("Failed to fetch dynamically imported module: /assets/x.js"))).not.toBeNull();
    expect(scrubEvent({ event: "web_error", properties: { kind: "api_failure" } })).not.toBeNull();
    expect(isNetworkNoise(null)).toBe(false);
    expect(isNetworkNoise({ event: "$exception", properties: {} })).toBe(false);
  });
  it("reads the flat message field too, and needs every message to be noise", () => {
    expect(isNetworkNoise({ event: "$exception", properties: { $exception_message: "Failed to fetch" } })).toBe(true);
    expect(isNetworkNoise(exc("Failed to fetch", { $exception_message: "boom" }))).toBe(false);
  });
  it("still scrubs urls on kept events", () => {
    const e = scrubEvent({ event: "x", properties: { $current_url: "https://a.b/c?token=1#h" } });
    expect(e?.properties?.$current_url).toBe("https://a.b/c");
  });
});

type Handler = (event: { request: unknown; respondWith: (p: Promise<unknown>) => void }) => void;

function loadSw(opts: { fetchFails: boolean; cache: Record<string, unknown> }) {
  const handlers: Record<string, Handler> = {};
  class FakeResponse {
    static error() {
      return { type: "error" };
    }
  }
  const self = { addEventListener: (n: string, h: Handler) => (handlers[n] = h), skipWaiting() {}, clients: { claim: () => Promise.resolve() }, location: { origin: "https://x.test" } };
  const caches = {
    match: (r: unknown) => Promise.resolve(opts.cache[typeof r === "string" ? r : (r as { url: string }).url]),
    open: () => Promise.resolve({ put() {}, addAll: () => Promise.resolve() }),
    keys: () => Promise.resolve([]),
    delete: () => Promise.resolve(true),
  };
  const fetch = () => (opts.fetchFails ? Promise.reject(new TypeError("Failed to fetch")) : Promise.resolve({ ok: true, type: "basic", clone: () => ({}) }));
  runInNewContext(readFileSync("public/sw.js", "utf8"), { self, caches, fetch, Response: FakeResponse, URL, Promise, console, setTimeout });
  return handlers;
}

async function run(url: string, mode: string, opts: Parameters<typeof loadSw>[0]) {
  const h = loadSw(opts);
  let out: unknown;
  h.fetch({ request: { url, method: "GET", mode, destination: mode === "navigate" ? "document" : "script", headers: { get: () => "text/html" } }, respondWith: (p) => (out = p) });
  return out as Promise<unknown>;
}

describe("service worker never answers with undefined", () => {
  it("offline document with nothing cached gets a network error response", async () => {
    expect(await run("https://x.test/", "navigate", { fetchFails: true, cache: {} })).toEqual({ type: "error" });
  });
  it("offline document falls back to the cached shell", async () => {
    const shell = { shell: true };
    expect(await run("https://x.test/", "navigate", { fetchFails: true, cache: { "/index.html": shell } })).toBe(shell);
  });
  it("offline static asset with nothing cached gets a network error response", async () => {
    expect(await run("https://x.test/assets/app.js", "no-cors", { fetchFails: true, cache: {} })).toEqual({ type: "error" });
  });
});

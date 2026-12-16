import { describe, expect, it } from "vitest";
import headers from "../public/_headers?raw";

describe("B042: Cloudflare Pages cache headers", () => {
  it("makes hashed assets immutable", () => {
    expect(headers).toMatch(/\/assets\/\*\s+Cache-Control: public, max-age=31536000, immutable/);
  });
  it("never caches the HTML shell or the service worker for long", () => {
    // The HTML document and sw.js must keep revalidating (stale documents kept phones on old builds).
    expect(headers).not.toMatch(/^\/\*/m);
    expect(headers).not.toMatch(/\/sw\.js/);
    expect(headers).not.toMatch(/\/index\.html/);
  });
});

import { describe, expect, it } from "vitest";
import { scrubEvent } from "./analytics";

describe("scrubEvent", () => {
  it("removes query strings, hashes and referrer queries from URLs", () => {
    const out = scrubEvent({
      event: "$pageview",
      properties: {
        $current_url: "https://app.example/chat?token=abc#x",
        $referrer: "https://mail.example/?u=a@b.c",
        other: "keep?this",
      },
    });
    expect(out?.properties).toEqual({
      $current_url: "https://app.example/chat",
      $referrer: "https://mail.example/",
      other: "keep?this",
    });
  });
  it("passes null and property-less events through", () => {
    expect(scrubEvent(null)).toBeNull();
    expect(scrubEvent({ event: "x" })).toEqual({ event: "x" });
  });
});

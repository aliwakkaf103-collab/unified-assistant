import { describe, expect, it } from "vitest";
import { isGoogleAuthorizationUrl } from "./safeNav";

describe("isGoogleAuthorizationUrl", () => {
  it("accepts the Google consent URL", () => {
    expect(isGoogleAuthorizationUrl("https://accounts.google.com/o/oauth2/v2/auth?client_id=x&state=y")).toBe(true);
  });
  it.each([
    "http://accounts.google.com/o/oauth2/v2/auth",
    "https://accounts.google.com.evil.example/auth",
    "https://evil.example/?u=accounts.google.com",
    "https://accounts.google.com@evil.example/auth",
    "https://user:pw@accounts.google.com/auth",
    "javascript:alert(1)",
    "data:text/html,<script>1</script>",
    "//accounts.google.com/auth",
    "/relative/path",
    "",
  ])("rejects %s", (u) => {
    expect(isGoogleAuthorizationUrl(u)).toBe(false);
  });
  it("rejects non-strings", () => {
    expect(isGoogleAuthorizationUrl(undefined)).toBe(false);
    expect(isGoogleAuthorizationUrl({ href: "https://accounts.google.com/" })).toBe(false);
  });
});

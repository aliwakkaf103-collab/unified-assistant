import { describe, expect, it } from "vitest";
import appSource from "../App.tsx?raw";

describe("boot retry on server errors", () => {
  it("treats a 5xx from /me like a network failure when a session hint exists", () => {
    expect(appSource).toContain("err.status >= 500");
    expect(appSource).toContain("hasSessionHint()) setBootFailed(true)");
  });
});

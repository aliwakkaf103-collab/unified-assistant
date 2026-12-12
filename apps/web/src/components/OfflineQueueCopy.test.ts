import { describe, expect, it } from "vitest";
import { TRANSLATIONS } from "../i18n/translations";
import { queueIndicatorKey } from "./OfflineQueue";

// Found in the mocked walkthrough: a plain 500 on send, with the browser online the
// whole time, showed "connection is back". The online+waiting line must be true in both cases.
describe("online failed-send notice", () => {
  it("is shown for online + waiting", () => {
    expect(queueIndicatorKey(true, 1)).toBe("queueBackOnline");
  });
  it("does not claim the connection came back", () => {
    expect(TRANSLATIONS.ar.queueBackOnline).not.toContain("رجع الاتصال");
    expect(TRANSLATIONS.en.queueBackOnline).not.toMatch(/connection is back/i);
    expect(TRANSLATIONS.ar.queueBackOnline).toContain("ما انرسلت");
    expect(TRANSLATIONS.en.queueBackOnline).toMatch(/not sent/i);
  });
});

import { describe, expect, it } from "vitest";
import { localizedNotification } from "./KnowledgeAndGovernanceScreens";

const t = (key: string) => `T:${key}`;

describe("localizedNotification", () => {
  it("localizes the Gmail expiry warning from payload.kind", () => {
    const out = localizedNotification(
      { notification_type: "gmail_token_maintenance", title: "Gmail connection expiring soon", body: "english", payload: '{"kind": "expiry_warning"}' },
      t as never,
    );
    expect(out).toEqual({ title: "T:notifGmailExpiringTitle", body: "T:notifGmailExpiringBody" });
  });

  it("localizes the Gmail re-auth notice", () => {
    const out = localizedNotification(
      { notification_type: "gmail_token_maintenance", title: "x", body: "y", payload: { kind: "refresh_failed" } },
      t as never,
    );
    expect(out.title).toBe("T:notifGmailReauthTitle");
  });

  it("keeps task notifications and unknown kinds as sent", () => {
    expect(localizedNotification({ notification_type: "task", title: "✅ خلصت: مهمة", body: "ملخص", payload: '{"task_id":"1"}' }, t as never)).toEqual({ title: "✅ خلصت: مهمة", body: "ملخص" });
    expect(localizedNotification({ notification_type: "gmail_token_maintenance", title: "a", body: "b", payload: "not json" }, t as never)).toEqual({ title: "a", body: "b" });
  });
});

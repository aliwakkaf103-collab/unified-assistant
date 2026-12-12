import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { PendingApprovalsCard } from "./CoreScreens";

const approvals = [
  { id: "1", status: "pending", action_type: "send_email", risk_level: "high", created_at: new Date().toISOString() },
  { id: "2", status: "pending", action_type: "delete_file", risk_level: "low", created_at: new Date().toISOString() },
];

describe("PendingApprovalsCard", () => {
  it("gives each approve/reject button a name that includes its action", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><PendingApprovalsCard approvals={approvals} onReload={async () => {}} onGoToApprovals={() => {}} /></I18nProvider>,
    );
    expect(html).toContain("send_email");
    expect(html).toContain("delete_file");
    expect(html.match(/aria-label="[^"]*: send_email"/g)?.length).toBe(2);
    expect(html.match(/aria-label="[^"]*: delete_file"/g)?.length).toBe(2);
  });
  it("shows the empty state with no buttons when nothing is pending", () => {
    const html = renderToStaticMarkup(
      <I18nProvider><PendingApprovalsCard approvals={[]} onReload={async () => {}} onGoToApprovals={() => {}} /></I18nProvider>,
    );
    expect(html).not.toContain("btn-mini");
  });
});

import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { ToolsAndApprovalsScreen } from "./KnowledgeAndGovernanceScreens";

const approvals = [
  { id: "1", status: "pending", action_type: "send_email", risk_level: "high" },
  { id: "2", status: "approved", action_type: "delete_file", risk_level: "low" },
];

describe("P08 approvals inbox", () => {
  const html = renderToStaticMarkup(
    <I18nProvider><ToolsAndApprovalsScreen tools={[]} approvals={approvals} onReload={async () => {}} /></I18nProvider>,
  );
  it("renders three filter buttons", () => {
    expect(html.match(/aria-pressed=/g)?.length).toBe(3);
  });
  it("offers a row checkbox only for pending rows plus select-all", () => {
    expect(html.match(/type="checkbox"/g)?.length).toBe(2);
    expect(html).toContain("send_email");
    expect(html).toContain("delete_file");
  });
  it("disables bulk buttons until something is selected", () => {
    expect(html.match(/disabled=""/g)?.length).toBeGreaterThanOrEqual(2);
  });
});

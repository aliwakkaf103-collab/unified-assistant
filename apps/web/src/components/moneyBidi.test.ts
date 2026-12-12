import { describe, expect, it } from "vitest";
import usage from "../subscriber/SubscriberUsageChart.tsx?raw";
import budget from "../subscriber/SubscriberBudgetCard.tsx?raw";
import overview from "../admin/security/BudgetOverviewPanel.tsx?raw";

// In an RTL paragraph a "$" before a number lands on the wrong side unless the
// amount is isolated. These spots print money inside Arabic text.
describe("money amounts are isolated for RTL", () => {
  it("budget card and overview use bdi", () => {
    expect(budget).toContain('<bdi dir="ltr">');
    expect(overview).toContain('<bdi dir="ltr">');
  });
  it("usage total and cost cell use bdi", () => {
    expect(usage).toMatch(/<bdi dir="ltr">\{formatUsd\(total, 4\)\}<\/bdi>/);
    expect(usage).toMatch(/<bdi dir="ltr">\{formatUsd\(cost, 4\)\}<\/bdi>/);
  });
});

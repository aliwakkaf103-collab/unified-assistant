import { describe, expect, it } from "vitest";
import budgetPanel from "./BudgetOverviewPanel.tsx?raw";
import auditPanel from "./AuditExplorerPanel.tsx?raw";
import emailPanel from "./EmailLogPanel.tsx?raw";
import healthPanel from "./IntegrationHealthPanel.tsx?raw";
import ratePanel from "./RateLimitPanel.tsx?raw";
import rulesPanel from "./RulesEditorPanel.tsx?raw";
// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
const globalCss = readFileSync(new URL("../../styles/global.css", import.meta.url), "utf8");

const panels: Record<string, string> = {
  BudgetOverviewPanel: budgetPanel,
  AuditExplorerPanel: auditPanel,
  EmailLogPanel: emailPanel,
  IntegrationHealthPanel: healthPanel,
  RateLimitPanel: ratePanel,
  RulesEditorPanel: rulesPanel,
};

// W30: at 390px the admin/security tables render as cards; every cell needs a
// data-label so the card rows are labelled (CSS reads content: attr(data-label)).
describe("admin table card layout (W30)", () => {
  it("every <td> in the admin .table-wrap tables carries a data-label", () => {
    for (const [name, src] of Object.entries(panels)) {
      const cells = src.match(/<td[\s>]/g) || [];
      const labeled = src.match(/<td data-label=/g) || [];
      expect(labeled.length, `${name}: ${labeled.length}/${cells.length} cells labelled`).toBe(cells.length);
      expect(cells.length, `${name} has no cells?`).toBeGreaterThan(0);
    }
  });

  it("the card layout CSS targets admin tables and ships before the W09 block", () => {
    const ruleIdx = globalCss.indexOf(".table-wrap > table:not(.data-table)");
    expect(ruleIdx).toBeGreaterThan(-1);
    const w09Idx = globalCss.indexOf("W09: touch targets");
    expect(ruleIdx).toBeLessThan(w09Idx);
    expect(w09Idx).toBeGreaterThan(-1);
    // Same media width as the existing .data-table card rule, so 390px is covered.
    expect(globalCss.slice(Math.max(0, ruleIdx - 400), ruleIdx)).toContain("@media (max-width: 768px)");
  });

  it("data-table card cells and admin card cells use the same label mechanism", () => {
    expect(globalCss).toContain(".data-table td::before");
    expect(globalCss).toContain(".table-wrap > table:not(.data-table) td::before");
  });
});

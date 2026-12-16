import { describe, expect, it } from "vitest";
import agentsList from "./SubscriberAgentsList.tsx?raw";
import memoryBrowser from "./SubscriberMemoryBrowser.tsx?raw";
import integrationsPage from "./SubscriberIntegrationsPage.tsx?raw";
import tasksPanel from "./SubscriberTasksPanel.tsx?raw";
import usageChart from "./SubscriberUsageChart.tsx?raw";
import documentsList from "./SubscriberDocumentsList.tsx?raw";
// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
const globalCss = readFileSync(new URL("../styles/global.css", import.meta.url), "utf8");

const panels: Record<string, string> = {
  SubscriberAgentsList: agentsList,
  SubscriberMemoryBrowser: memoryBrowser,
  SubscriberIntegrationsPage: integrationsPage,
  SubscriberTasksPanel: tasksPanel,
  SubscriberUsageChart: usageChart,
  SubscriberDocumentsList: documentsList,
};

// W30 follow-up: subscriber tables already render as cards at <=768px via the
// shared .data-table rule; every cell needs a data-label so the card rows are
// labelled (CSS reads content: attr(data-label)).
describe("subscriber table card labels (W30 follow-up)", () => {
  it("every <td> in the subscriber .data-table tables carries a data-label", () => {
    for (const [name, src] of Object.entries(panels)) {
      expect(src).toContain('<table className="data-table">');
      const cells = src.match(/<td[\s>]/g) || [];
      const labeled = src.match(/<td data-label=/g) || [];
      expect(labeled.length, `${name}: ${labeled.length}/${cells.length} cells labelled`).toBe(cells.length);
      expect(cells.length, `${name} has no cells?`).toBeGreaterThan(0);
    }
  });

  it("labels reuse the existing column header i18n keys (no new strings)", () => {
    // spot-check one key per table is present in both source and translations
    const translations = readFileSync(new URL("../i18n/translations.ts", import.meta.url), "utf8");
    for (const key of ["subAgentsColId", "subMemoryColSubject", "subIntegrationsColProvider", "subTasksColTitle", "subUsageColModel", "subDocsColName"]) {
      const inPanels = Object.values(panels).some((src) => src.includes(`data-label={t("${key}")}`));
      expect(inPanels, `${key} not used as a data-label`).toBe(true);
      const keyCount = (translations.match(new RegExp(`${key}:`, "g")) || []).length;
      expect(keyCount, `${key} must exist in ar and en blocks`).toBe(2);
    }
  });

  it("the shared .data-table card rule ships at <=768px", () => {
    expect(globalCss).toContain(".data-table td::before");
    const ruleIdx = globalCss.indexOf(".data-table td::before");
    const mediaIdx = globalCss.lastIndexOf("@media (max-width: 768px)", ruleIdx);
    expect(mediaIdx).toBeGreaterThan(-1);
    expect(globalCss.slice(mediaIdx + 1, ruleIdx)).not.toContain("@media"); // no closer/nested media block in between
  });
});

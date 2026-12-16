import { describe, expect, it } from "vitest";
import appSource from "../App.tsx?raw";
import govSource from "./KnowledgeAndGovernanceScreens.tsx?raw";
import knowledgeSource from "./KnowledgeScreen.tsx?raw";

describe("B032: Documents screen is its own chunk", () => {
  it("App loads KnowledgeScreen from its own module", () => {
    expect(appSource).toMatch(/import\("\.\/screens\/KnowledgeScreen"\)/);
    expect(appSource).not.toMatch(/KnowledgeAndGovernanceScreens"\)\.then\(\(m\) => \(\{ default: m\.KnowledgeScreen/);
  });
  it("the governance module no longer carries the upload code", () => {
    expect(govSource).not.toContain("export function KnowledgeScreen");
    expect(govSource).not.toContain("uploadWithProgress");
    expect(knowledgeSource).toContain("export function KnowledgeScreen");
  });
});

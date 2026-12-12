import { describe, expect, it } from "vitest";
import { takePendingDraft, setPendingDraft } from "./pendingDraft";
import { TRANSLATIONS as translations } from "../i18n/translations";

describe("pendingDraft", () => {
  it("hands a draft over exactly once", () => {
    setPendingDraft({ name: "x", manifest: {}, validation_errors: [], dropped_tools: ["shell"] });
    expect(takePendingDraft()?.dropped_tools).toEqual(["shell"]);
    expect(takePendingDraft()).toBeNull();
  });
  it("has AR and EN copy for the chat button", () => {
    for (const k of ["makeSkill", "makeSkillBusy", "sfFromChat", "sfDroppedTools"]) {
      expect((translations.ar as Record<string, string>)[k]).toBeTruthy();
      expect((translations.en as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
